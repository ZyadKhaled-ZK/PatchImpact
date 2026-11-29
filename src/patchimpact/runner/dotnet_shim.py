"""Dotnet shim runner: executes Unity-style `[Test]` methods without a Unity licence.

It generates a throw-away csproj that compiles the *worktree's* scripts plus the
harness, then emits NUnit3 XML identical in shape to Unity Test Framework
output. That keeps the results pipeline and the classification logic identical
between local runs and real Unity CI runs.
"""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

from ..config import RunnerConfig
from ..errors import BuildFailure, EnvironmentFailure, RunnerError
from ..logging import Logger
from .base import RunnerArtifacts

_CSPROJ = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>{framework}</TargetFramework>
    <Nullable>disable</Nullable>
    <ImplicitUsings>disable</ImplicitUsings>
    <EnableDefaultCompileItems>false</EnableDefaultCompileItems>
    <AssemblyName>PatchImpactShim</AssemblyName>
    <RootNamespace>PatchImpact.Shim</RootNamespace>
    <NoWarn>CS0169;CS0649;CS0414;CS0219;CS8632</NoWarn>
    <GenerateAssemblyInfo>false</GenerateAssemblyInfo>
    <Deterministic>true</Deterministic>
    <LangVersion>9.0</LangVersion>
  </PropertyGroup>
  <ItemGroup>
    <Compile Include="{harness}/Program.cs" />
    <Compile Include="{harness}/Shims/**/*.cs" />
{sources}
  </ItemGroup>
</Project>
"""


class DotnetShimRunner:
    name = "shim"

    def __init__(self, cfg: RunnerConfig, repo_root: Path, logger: Logger | None = None) -> None:
        self.cfg = cfg
        self.repo_root = Path(repo_root)
        self.logger = logger
        self.harness = self._resolve_harness()

    def _resolve_harness(self) -> Path:
        """The harness ships with PatchImpact, not with the analysed repository."""
        configured = Path(self.cfg.shim.harness_dir)
        if configured.is_absolute():
            return configured
        package_root = Path(__file__).resolve().parents[3]
        for candidate in (self.repo_root / configured, package_root / configured):
            if (candidate / "Program.cs").exists():
                return candidate.resolve()
        return (package_root / configured).resolve()

    # ------------------------------------------------------------------ #
    def check_available(self) -> tuple[bool, str]:
        dotnet = shutil.which(self.cfg.shim.dotnet)
        if dotnet is None:
            return False, f"`{self.cfg.shim.dotnet}` مش موجود على PATH"
        if not (self.harness / "Program.cs").exists():
            return False, f"الـ shim harness مش موجود: {self.harness}"
        return True, dotnet

    def _target_framework(self) -> str:
        """Match the SDK's own TFM so no NuGet reference packs are needed."""
        configured = (self.cfg.shim.target_framework or "auto").strip()
        if configured and configured.lower() != "auto":
            return configured
        try:
            out = subprocess.run(
                [self.cfg.shim.dotnet, "--version"], capture_output=True, text=True, timeout=60
            ).stdout.strip()
            major = int(out.split(".")[0])
            return f"net{major}.0"
        except (OSError, ValueError, subprocess.SubprocessError):
            return "net8.0"

    # ------------------------------------------------------------------ #
    def run(self, tests: list[str], worktree: Path, out_dir: Path, label: str) -> RunnerArtifacts:
        ok, detail = self.check_available()
        if not ok:
            raise EnvironmentFailure(detail)

        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        project_dir = out_dir / f"shim-{label}"
        project_dir.mkdir(parents=True, exist_ok=True)
        xml_path = out_dir / f"{label}.xml"
        log_path = out_dir / f"{label}.log"
        filter_path = project_dir / "filter.txt"
        filter_path.write_text("\n".join(tests), encoding="utf-8")

        sources: list[str] = []
        for pattern in self.cfg.shim.source_globs:
            for file in sorted(Path(worktree).glob(pattern)):
                sources.append(f'    <Compile Include="{file.as_posix()}" />')
        if not sources:
            raise RunnerError(f"مفيش ملفات C# مطابقة لـ source_globs في {worktree}")

        csproj = project_dir / "PatchImpactShim.csproj"
        csproj.write_text(_CSPROJ.format(
            framework=self._target_framework(),
            harness=self.harness.as_posix(),
            sources="\n".join(sources),
        ), encoding="utf-8")
        # Isolate restore from whatever machine/user NuGet.config exists: the shim
        # needs zero packages, and a broken local source must not fail the build.
        (project_dir / "NuGet.config").write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n'
            "<configuration>\n  <packageSources>\n    <clear />\n  </packageSources>\n"
            "</configuration>\n",
            encoding="utf-8",
        )

        build_out = project_dir / "bin"
        started = time.time()
        build = self._exec(
            [self.cfg.shim.dotnet, "build", str(csproj), "-c", "Release",
             "-o", str(build_out), "--nologo", "-v", "q"],
            cwd=project_dir, timeout=self.cfg.timeout_s,
        )
        if build.returncode != 0:
            log_path.write_text(build.stdout + "\n" + build.stderr, encoding="utf-8")
            raise BuildFailure(
                "فشل ترجمة المشروع (compile error) — ده مش Regression، الكود نفسه مش بيتبني",
                log=str(log_path),
                output=(build.stdout + build.stderr)[-4000:],
            )

        dll = build_out / "PatchImpactShim.dll"
        run = self._exec(
            [self.cfg.shim.dotnet, str(dll), "--filter", str(filter_path), "--out", str(xml_path)],
            cwd=project_dir, timeout=self.cfg.timeout_s,
        )
        log_path.write_text(run.stdout + "\n" + run.stderr, encoding="utf-8")
        if not xml_path.exists():
            raise EnvironmentFailure(
                f"الـ shim مأنتجش ملف نتائج (exit={run.returncode})",
                log=str(log_path),
            )
        return RunnerArtifacts(
            runner=self.name, xml_path=xml_path, log_path=log_path,
            duration_s=round(time.time() - started, 2), exit_code=run.returncode,
            test_count=len(tests),
        )

    # ------------------------------------------------------------------ #
    def _exec(self, cmd: list[str], cwd: Path, timeout: int) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(
                cmd, cwd=str(cwd), capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=timeout,
            )
        except FileNotFoundError as exc:
            raise EnvironmentFailure(f"مش قادر أشغّل {cmd[0]}") from exc
        except subprocess.TimeoutExpired as exc:
            raise RunnerError(f"التشغيل تجاوز الـ timeout ({timeout}s)") from exc
