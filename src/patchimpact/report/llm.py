"""LLM-backed issue narration (FR-33).

Hard rules:
  * the model never decides *which* tests run — selection is already frozen;
  * only paths, names, the failure message and the stack trace head are sent
    (NFR-5), never file contents;
  * output must match a strict JSON schema, otherwise it is rejected and the
    caller falls back to a deterministic template.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass

import requests

from ..config import LLMConfig
from ..errors import LLMError
from ..logging import Logger

SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "likely_cause": {"type": "string"},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
        "next_steps": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "likely_cause", "confidence", "next_steps"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "أنت مهندس QA في مشروع Unity. مهمتك كتابة ملخص قصير ودقيق لـ Regression "
    "لفتح GitHub Issue. القرارات (أي اختبار اتشغّل) اتاخدت مسبقاً من تحليل ثابت، "
    "فمتقترحش تغيير الاختيار. اكتب بالعربية الفصحى المبسطة مع المصطلحات التقنية "
    "بالإنجليزية. لو مش متأكد من السبب، قول ده بصراحة وقلل الـ confidence. "
    "أرجع JSON فقط."
)


@dataclass
class IssueSummary:
    summary: str
    likely_cause: str
    confidence: str
    next_steps: list[str]
    source: str = "llm"          # llm | template

    def as_dict(self) -> dict:
        return {
            "summary": self.summary,
            "likely_cause": self.likely_cause,
            "confidence": self.confidence,
            "next_steps": list(self.next_steps),
            "source": self.source,
        }


def _validate(data: object) -> IssueSummary:
    if not isinstance(data, dict):
        raise LLMError("LLM output is not a JSON object")
    for key in ("summary", "likely_cause", "confidence", "next_steps"):
        if key not in data:
            raise LLMError(f"LLM output missing key: {key}")
    if not isinstance(data["summary"], str) or not data["summary"].strip():
        raise LLMError("summary must be a non-empty string")
    if not isinstance(data["likely_cause"], str):
        raise LLMError("likely_cause must be a string")
    if data["confidence"] not in {"low", "medium", "high"}:
        raise LLMError("confidence must be low|medium|high")
    steps = data["next_steps"]
    if not isinstance(steps, list) or not all(isinstance(s, str) for s in steps):
        raise LLMError("next_steps must be a list of strings")
    return IssueSummary(
        summary=data["summary"].strip()[:1200],
        likely_cause=data["likely_cause"].strip()[:1200],
        confidence=data["confidence"],
        next_steps=[s.strip()[:300] for s in steps][:6],
    )


class LLMReporter:
    def __init__(self, cfg: LLMConfig, logger: Logger | None = None) -> None:
        self.cfg = cfg
        self.logger = logger

    @property
    def available(self) -> bool:
        return bool(self.cfg.enabled and self.cfg.token)

    def summarize(self, payload: dict) -> IssueSummary:
        if not self.available:
            raise LLMError("LLM disabled or missing API key")

        body = {
            "model": self.cfg.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            "temperature": 0.2,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "patchimpact_issue",
                    "strict": True,
                    "schema": SCHEMA,
                },
            },
        }
        headers = {
            "Authorization": f"Bearer {self.cfg.token}",
            "Content-Type": "application/json",
        }
        url = f"{self.cfg.base_url}/chat/completions"

        last_error = "unknown"
        for attempt in range(1, self.cfg.max_retries + 1):
            try:
                resp = requests.post(url, headers=headers, json=body, timeout=self.cfg.timeout_s)
            except requests.RequestException as exc:
                last_error = exc.__class__.__name__
                self._backoff(attempt, last_error)
                continue
            if resp.status_code >= 400:
                last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
                self._backoff(attempt, last_error)
                continue
            try:
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                parsed = json.loads(content)
                return _validate(parsed)
            except (KeyError, IndexError, TypeError, json.JSONDecodeError, LLMError) as exc:
                last_error = f"invalid payload: {exc}"
                self._backoff(attempt, last_error)
                continue
        raise LLMError(f"LLM failed after {self.cfg.max_retries} attempts: {last_error}")

    def _backoff(self, attempt: int, reason: str) -> None:
        if self.logger:
            self.logger.warn(f"LLM attempt {attempt} failed: {reason}")
        time.sleep(min(2 ** (attempt - 1), 8))


def template_summary(payload: dict) -> IssueSummary:
    """Deterministic fallback used when the LLM is unavailable or misbehaves."""
    test_id = payload.get("test_id", "unknown test")
    suspects = payload.get("suspects") or []
    suspect_text = ", ".join(suspects[:3]) if suspects else "غير معروف"
    return IssueSummary(
        summary=(
            f"الاختبار `{test_id}` كان ناجحاً على الـ base وبقى فاشلاً على الـ head. "
            f"الملفات المشتبه فيها: {suspect_text}."
        ),
        likely_cause="ملخص آلي (الـ LLM مش متاح حالياً) — راجع الـ diff والـ stack trace.",
        confidence="low",
        next_steps=[
            "شغّل الاختبار محلياً على الـ head للتأكد",
            "راجع الملفات المشتبه فيها في الـ diff",
            "راجع الـ stack trace المرفق",
        ],
        source="template",
    )
