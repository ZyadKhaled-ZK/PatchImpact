# PatchImpact — نتائج سيناريوهات الـ Demo

اتولّد آلياً بواسطة `demo/scenarios/run_all.py`.

| السيناريو | الوصف | النتيجة | مختار/الكل | تقليل | Regressions | Issues |
|---|---|---|---|---|---|---|
| S1 | تغيير معادلة الضرر (Regression حقيقي) | **PASS** | 7/27 | 74% | 2 | 2 |

**متوسط التقليل:** 74.1% (الهدف من الـ SRS: ≥ 50%)

## تفاصيل الفحوصات

### S1 — تغيير معادلة الضرر (Regression حقيقي)

- ✅ regressions == ['PatchImpact.Tests.CombatResolverTests.ApplyDamage_WithArmor_UsesCalculator', 'PatchImpact.Tests.DamageCalculatorTests.Compute_HalfArmor_HalvesDamage'] (وجدنا: ['PatchImpact.Tests.CombatResolverTests.ApplyDamage_WithArmor_UsesCalculator', 'PatchImpact.Tests.DamageCalculatorTests.Compute_HalfArmor_HalvesDamage'])
- ✅ selected <= 12 (وجدنا 7)
- ✅ issues >= 2 (وجدنا 2)

## إعادة التشغيل

```bash
python demo/scenarios/run_all.py
patchimpact metrics --out runs-demo
```
