using System;
using PatchImpact.Core;

namespace PatchImpact.Gameplay
{
    /// <summary>Glue between the damage formula and the health model.</summary>
    public static class CombatResolver
    {
        public static int ApplyDamage(Health target, int rawDamage, int armor)
        {
            if (target == null) throw new ArgumentNullException(nameof(target));
            if (target.IsDead) return 0;
            int damage = DamageCalculator.Compute(rawDamage, armor);
            return target.Damage(damage);
        }
    }
}
