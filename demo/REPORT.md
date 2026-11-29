# PatchImpact — نتائج سيناريوهات الـ Demo

اتولّد آلياً بواسطة `demo/scenarios/run_all.py`.

| السيناريو | الوصف | النتيجة | مختار/الكل | تقليل | Regressions | Issues |
|---|---|---|---|---|---|---|
| S1 | تغيير معادلة الضرر (Regression حقيقي) | **PASS** | 7/27 | 74% | 2 | 2 |
| S2 | تغيير اسم حقل متسلسل في Prefab (كشف عبر GUID) | **PASS** | 7/27 | 74% | 0 | 0 |
| S3 | Refactor بدون تغيير سلوك | **PASS** | 7/27 | 74% | 0 | 0 |
| S4 | تغيير غير مؤثر (README) | **PASS** | 0/27 | 100% | 0 | 0 |
| S5 | تغيير في asmdef (Fallback لكل الاختبارات) | **PASS** | 27/27 | 0% | 0 | 0 |
| S6 | كود جديد بدون اختبارات (Test Gap) | **PASS** | 0/27 | 100% | 0 | 0 |

**متوسط التقليل:** 70.4% (الهدف من الـ SRS: ≥ 50%)

## تفاصيل الفحوصات

### S1 — تغيير معادلة الضرر (Regression حقيقي)

- ✅ regressions == ['PatchImpact.Tests.CombatResolverTests.ApplyDamage_WithArmor_UsesCalculator', 'PatchImpact.Tests.DamageCalculatorTests.Compute_HalfArmor_HalvesDamage'] (وجدنا: ['PatchImpact.Tests.CombatResolverTests.ApplyDamage_WithArmor_UsesCalculator', 'PatchImpact.Tests.DamageCalculatorTests.Compute_HalfArmor_HalvesDamage'])
- ✅ selected <= 12 (وجدنا 7)
- ✅ issues >= 2 (وجدنا 2)

### S2 — تغيير اسم حقل متسلسل في Prefab (كشف عبر GUID)

- ✅ regressions == [] (وجدنا: [])
- ✅ selected <= 12 (وجدنا 7)
- ✅ impact includes Assets/Prefabs/Player.prefab
- ✅ impact includes Assets/Scripts/Unity/PlayerHealthBehaviour.cs
- ✅ serialization issue on `maximumHealth`

### S3 — Refactor بدون تغيير سلوك

- ✅ regressions == [] (وجدنا: [])
- ✅ selected <= 8 (وجدنا 7)

### S4 — تغيير غير مؤثر (README)

- ✅ regressions == [] (وجدنا: [])
- ✅ selected == 0 (وجدنا 0)
- ✅ issues <= 0 (وجدنا 0)

### S5 — تغيير في asmdef (Fallback لكل الاختبارات)

- ✅ regressions == [] (وجدنا: [])
- ✅ fallback triggered

### S6 — كود جديد بدون اختبارات (Test Gap)

- ✅ regressions == [] (وجدنا: [])
- ✅ test gap on Assets/Scripts/Gameplay/ComboSystem.cs

## إعادة التشغيل

```bash
python demo/scenarios/run_all.py
patchimpact metrics --out runs-demo
```
