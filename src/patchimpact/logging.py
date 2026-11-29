"""Structured logging with secret redaction (NFR-4)."""

from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import Any

_SECRET_ENV_HINTS = ("TOKEN", "KEY", "SECRET", "PASSWORD", "LICENSE")

_PATTERNS = [
    (re.compile(r"(ghp_|gho_|ghu_|ghs_|ghr_)[A-Za-z0-9]{20,}"), r"\1***"),
    (re.compile(r"sk-[A-Za-z0-9\-_]{16,}"), "sk-***"),
    (re.compile(r"(Authorization:\s*)(\S+)", re.I), r"\1***"),
]


def ensure_utf8_console() -> None:
    """Arabic report text must not crash on Windows cp1252 consoles."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def _secret_values() -> list[str]:
    values = []
    for name, value in os.environ.items():
        if not value or len(value) < 8:
            continue
        if any(hint in name.upper() for hint in _SECRET_ENV_HINTS):
            values.append(value)
    return values


def redact(text: str) -> str:
    """Strip anything that looks like a credential from a log line."""
    if not text:
        return text
    for value in _secret_values():
        if value in text:
            text = text.replace(value, "***")
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


class Logger:
    """Human-readable console output + JSONL file log for one run."""

    def __init__(self, verbose: bool = False, jsonl_path: str | None = None):
        ensure_utf8_console()
        self.verbose = verbose
        self.jsonl_path = jsonl_path
        self._start = time.time()
        self._jsonl_prepared: str | None = None
        if jsonl_path:
            self._prepare_jsonl()

    def _prepare_jsonl(self) -> None:
        if not self.jsonl_path or self._jsonl_prepared == self.jsonl_path:
            return
        parent = os.path.dirname(self.jsonl_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._jsonl_prepared = self.jsonl_path

    def _emit(self, level: str, msg: str, **fields: Any) -> None:
        elapsed = time.time() - self._start
        safe = redact(msg)
        if level in {"debug"} and not self.verbose:
            pass
        else:
            prefix = {"info": "  ", "warn": "! ", "error": "x ", "step": "> ", "debug": "  "}[level]
            print(f"{prefix}{safe}", file=sys.stderr if level == "error" else sys.stdout)
        if self.jsonl_path:
            self._prepare_jsonl()
            record = {"t": round(elapsed, 3), "level": level, "msg": safe}
            if fields:
                record["fields"] = json.loads(redact(json.dumps(fields, ensure_ascii=False, default=str)))
            with open(self.jsonl_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def step(self, msg: str, **fields: Any) -> None:
        self._emit("step", msg, **fields)

    def info(self, msg: str, **fields: Any) -> None:
        self._emit("info", msg, **fields)

    def warn(self, msg: str, **fields: Any) -> None:
        self._emit("warn", msg, **fields)

    def error(self, msg: str, **fields: Any) -> None:
        self._emit("error", msg, **fields)

    def debug(self, msg: str, **fields: Any) -> None:
        self._emit("debug", msg, **fields)


class NullLogger(Logger):
    def __init__(self) -> None:  # pragma: no cover - trivial
        super().__init__(verbose=False, jsonl_path=None)

    def _emit(self, level: str, msg: str, **fields: Any) -> None:
        return
