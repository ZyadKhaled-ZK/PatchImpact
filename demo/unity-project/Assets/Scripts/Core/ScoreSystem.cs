using System;

namespace PatchImpact.Core
{
    /// <summary>Score with a kill-combo multiplier.</summary>
    public class ScoreSystem
    {
        public int Score { get; private set; }
        public int Combo { get; private set; }

        public void AddKill(int basePoints)
        {
            if (basePoints < 0) throw new ArgumentOutOfRangeException(nameof(basePoints));
            Combo += 1;
            Score += basePoints * Combo;
        }

        public void AddPickup(int points)
        {
            if (points < 0) throw new ArgumentOutOfRangeException(nameof(points));
            Score += points;
            Combo = 0;
        }

        public void Reset()
        {
            Score = 0;
            Combo = 0;
        }
    }
}
