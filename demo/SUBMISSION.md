# PatchImpact — حزمة تقديم الهاكاثون

> صفحة واحدة جاهزة تفتح قدامك أثناء التنفيذ: [`demo/RUNBOOK.html`](RUNBOOK.html)
> موقع ديمو تفاعلي بالإنجليزي يعرض كل النتائج من المتصفح: [`demo/site/index.html`](site/index.html)

**Track:** `05 — Agent infrastructure` (أساسي) · `04 — Community & operations` (ثانوي)
**الفريق:** The Hideout · **Repo:** https://github.com/ZyadKhaled-ZK/PatchImpact

> انسخ مباشرة من القسم «النص الجاهز للصق» إلى خانة `Submit Project`. الباقي ملاحظات لك وللمحكم.

---

## النص الجاهز للصق

**العنوان:** PatchImpact — agent مسؤول يختار اختبارات Unity ويبلّغ عن الانحدارات بسجل قرارات قابل للتدقيق

**الوصف:**

PatchImpact وكيل CI لمشروعات Unity يحول diff أي commit/PR إلى فعل مسؤول ومقاس: يبني خريطة `Script ↔ GUID ↔ Prefab/Scene` من AST الخاص بـ C# وملفات `.meta`، يقرر أي اختبارات يمكن أن تتأثر، يشغّلها على نسخ معزولة من base وhead، يصنّف كل فشل (regression / pre-existing / flaky / unverified)، ثم يفتح GitHub Issue باللغة العربية — وكل ذلك بسجل قرارات مكتوب.

المشكلة الحقيقية: تشغيل كل الاختبارات على كل PR بطيء، واختيار subset يدوي يفوت انحدارات صامتة في أصول Unity (تغيير اسم حقل متسلسل في prefab لا يظهر في الـ C# diff). حنا ماذهبش لحل وسط عشوائي؛ حنا نموذج حالة + قرارات محددة.

كيف اشتغلنا (حسب THE SYSTEM في الـ brief):

1. **Evidence + state:** `git worktree` منفصل لكل من base وhead، فهرسة شجرة كاملة مرة واحدة (C# AST عبر tree-sitter، GUIDs، asmdef، prefab/scene YAML)، وتسجيل الـ SHAs والمدخلات في `decisions.jsonl`.
2. **Typed decision graph:** سبع فئات قرارات مسجّلة (`state`, `scope`, `selection`, `fallback`, `runner`, `classification`, `narration`, `permission`, `publication`)، لكل منها قاعدة، صانع، ثقة، دليل، علم تصعيد، وأثر جانبي. الملف الناتج `audit.md` يقرأه الإنسان في ثوانٍ.
3. **Structured judgment:** حواف الرسم البيانى بأوزان (GUID 0.95، استخدام سكريبت 0.85، namespace 0.55) وإغلاق متعدٍ حتى عمق 3. الاختبار يُشغّل فقط إذا `link × confidence ≥ 0.5`. قواعد حتمية للتأكد الكلي عند تغيير `ProjectSettings`, `manifest.json`, `.asmdef`، أو حذف سكريبت المشار إليه — صفر استبعاد خاطئ.
4. **Optional LLM worker:** `gpt-4o-mini` يكتب **نص الـ Issue فقط**. لا يختار اختباراً، ولا يصنّف فشلاً، ولا يقرر نشراً. عند غياب المفتاح أو فشل API: قالب عربي حتمي + وسم `needs-summary` + `status=degraded`، والانحدار ما يضيعش.
5. **Permission + action:** `PermissionGate` يرفض النشر الحقيقي إلا بـ `--live-issues` صريح + `mode=github` + `github.repo` + `GITHUB_TOKEN`، ويقيد النشر بـ 10 issues للتشغيل، ويمسح بصمة (fingerprint) محلية ثم على GitHub قبل الإنشاء. كل أثر موثّق بـ `dry-run` أو `github:create_issue`.
6. **Escalate + evaluate:** الفشل غير المتحقق منه، فشل البناء، الـ fallback، وفشل الـ LLM كلها `escalated: true` في السجل. إعادة التشغيل تنتج نفس البصمة فتُسكَّب بدل تكرار الإزعاج.

**الأدلة:**
- 6 سيناريوهات S1–S6 على مشروع Unity حقيقي (27 اختبار): متوسط تقليل **70.4%** مع التقاط كل الانحدارات المزروعة. `demo/REPORT.md`.
- S1: 7/27 اختبار، انحداران حقيقيان، issueان. S2: كشف تغيير حقل `maximumHealth` في prefab عبر GUID رغم أن diff كان YAML فقط. S5: fallback كامل 27/27 عند تغيير asmdef. S6: اكتشاف فجوة اختبار في `ComboSystem.cs`.
- 49 اختبار وحدة/تكامل (pytest) تغطي الرسم البياني، المحللات، التصنيف، الحوكمة، والـ pipeline.
- مثال سجل حقيقي من التشغيل: 8 قرارات، تصعيد واحد ناتج عن غياب مفتاح LLM، نشر `dry-run` — `runs-demo/20261129-043058-8056a50/audit.md`.

**التشغيل:**
```bash
git clone https://github.com/ZyadKhaled-ZK/PatchImpact.git && cd PatchImpact
python -m venv .venv && .venv\Scripts\activate   # أو source .venv/bin/activate
pip install -e .
python demo/gen_meta.py
python demo/scenarios/run_all.py                 # S1..S6
python -m pytest tests -q
```

**الحدود المعروفة (بصراحة):** الـ Unity CLI محقّق في CI عبر GameCI ولم يُختبر محلياً لغياب الترخيص؛ الـ shim يشغّل pure C# فقط؛ روابط coverage استنتاجية ويمكن استبدالها بخريطة صريحة؛ dedup يطابق issues التي أنشأها PatchImpact فقط. الهدف ما كانش «أذكى نموذج»، كان «نظام ما يكذبش عن اللي عمله».

---

## سيناريو الديمو (3 دقائق)

| الوقت | العرض | ماذا تقول |
|---|---|---|
| 0:00–0:25 | افتح `demo/REPORT.md` | «27 اختبار، 6 سيناريوهات، 70.4% تقليل متوسط — بس الأهم إن مفيش انحدار فات.» |
| 0:25–1:00 | شغّل `python demo/scenarios/run_all.py S1` | «تغيير معادلة الضرر → 7 اختبارات بس → انحداران → issue عربي.» |
| 1:00–1:35 | افتح `plan.md` و`graph.json` | «كل اختبار مختار له دليل: مسار الحواف من الملف المتغير. والـ 20 الباقية مستبعدة بسبب قاعدة، مش مزاج.» |
| 1:35–2:10 | افتح `decisions.jsonl` / `audit.md` | «ثمانية قرارات قبل النشر. الـ LLM ظهر مرة واحدة بس: narration، واتسجّل كـ template + تصعيد.» |
| 2:10–2:40 | شغّل `S2` ثم افتح الـ issue | «تغيير prefab فقط… الرابط عبر GUID وصل للسكريبت واكتشف serialization issue. ده اللي الـ diff النصي ما يشوفهوش.» |
| 2:40–3:00 | افتح `issue-registry.json` وأعد S1 | «نفس البصمة → `deduplicated-local`.Actions عندها ذاكرة، مش spam.» |

> سجّل الشاشة أثناء الأوامر دي وارفع الفيديو في صفحة الفعالية. لينك الفيديو: `__________`.

---

## خريطة التحكيم (للمحكم / لنفسك)

| عنصر الـ brief | أين في المشروع | دليل قابل للفتح |
|---|---|---|
| Evidence + state | worktrees منفصلة + فهرسة كاملة | `plan.json`, `graph.json` |
| Typed decision graph | 9 أنواع قرار: state, scope, selection, fallback, runner, classification, narration, permission, publication | `decisions.jsonl`, `audit.md` |
| Structured judgment | أوزان الحواف + عتبة 0.5 + fallback | `src/patchimpact/analysis/`, `selection/` |
| Optional LLM worker | prose فقط، degradation محترم | `report/llm.py`, وسم `needs-summary` |
| Permission + action | gate + cap + fingerprint dedup | `governance.py`, `report/issue.py` |
| Escalate + evaluate | تصعيد + rebuild + reruns + metrics | `audit.md`, `demo/REPORT.md`, `pytest` |
| Test side effects, not strings |/issues تُكتب ملفات فعلية في `issues/` ثم dry-run أو GitHub | `runs/<id>/issues/*` |
| An agent that can be audited | سجل مرتب زمنياً بكل مدخل/مخرج | `runs/<id>/audit.md` |
| Two agents, one accountable task | المحلل الثابت يقرر، الـ narrator يكتب، الـ gate ينفّذ | فصل الوحدات |

---

## ملاحظات قبل الرفع

- [ ] سجّل الفيديو (3 دقائق) وضع لينكه في صفحة الفعالية.
- [ ] ارفع الحزمة دي كـ `Submit Project` أو الصق النص أعلاه.
- [ ] لو حابب issues حقيقية في الديمو: اضف `UNITY_LICENSE` و `OPENAI_API_KEY` في إعدادات الـ repo، ثم شغّل workflow بعد `--live-issues`. الديمو الحالي يعمل كامل بدون أسرار.
- [ ] حدّث الـ repo بأحدث التغييرات: `git add -A && git commit -m "Add governance rails and hackathon submission" && git push`.
