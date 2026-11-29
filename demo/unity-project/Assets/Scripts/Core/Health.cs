using System;

namespace PatchImpact.Core
{
    /// <summary>Pure C# health model (no UnityEngine dependency so it runs in the shim too).</summary>
    public class Health
    {
        private int current;

        public Health(int max)
        {
            if (max <= 0) throw new ArgumentOutOfRangeException(nameof(max));
            Max = max;
            current = max;
        }

        public int Max { get; private set; }
        public int Current { get { return current; } }
        public bool IsDead { get { return current <= 0; } }

        /// <summary>Applies damage and returns how much was actually removed.</summary>
        public int Damage(int amount)
        {
            if (amount < 0) throw new ArgumentOutOfRangeException(nameof(amount));
            int before = current;
            current = Math.Max(0, current - amount);
            return before - current;
        }

        /// <summary>Applies healing and returns how much was actually restored.</summary>
        public int Heal(int amount)
        {
            if (amount < 0) throw new ArgumentOutOfRangeException(nameof(amount));
            int before = current;
            current = Math.Min(Max, current + amount);
            return current - before;
        }
    }
}
