using System;

namespace PatchImpact.Core
{
    /// <summary>Damage formula with linear armor mitigation.</summary>
    public static class DamageCalculator
    {
        public static int Compute(int baseDamage, int armor, float multiplier = 1f)
        {
            if (baseDamage < 0) throw new ArgumentOutOfRangeException(nameof(baseDamage));
            if (armor < 0) armor = 0;

            float reduction = armor / (armor + 100f);
            float raw = baseDamage * (1f - reduction) * multiplier;
            int result = (int)Math.Round(raw);
            return Math.Max(1, result);
        }
    }
}
