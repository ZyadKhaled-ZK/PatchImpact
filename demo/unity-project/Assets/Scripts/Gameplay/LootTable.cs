using System;
using System.Collections.Generic;

namespace PatchImpact.Gameplay
{
    /// <summary>Weighted loot table with deterministic rolls (seeded, no UnityEngine.Random).</summary>
    public class LootTable
    {
        private readonly List<string> ids = new List<string>();
        private readonly List<int> weights = new List<int>();
        private int totalWeight;

        public LootTable(IEnumerable<KeyValuePair<string, int>> entries)
        {
            if (entries == null) throw new ArgumentNullException(nameof(entries));
            foreach (var entry in entries)
            {
                if (entry.Value <= 0) continue;
                ids.Add(entry.Key);
                weights.Add(entry.Value);
                totalWeight += entry.Value;
            }
        }

        public int Count { get { return ids.Count; } }

        public string Roll(int seed)
        {
            if (ids.Count == 0) return null;
            int normalized = seed % totalWeight;
            if (normalized < 0) normalized += totalWeight;
            int cursor = 0;
            for (int i = 0; i < ids.Count; i++)
            {
                cursor += weights[i];
                if (normalized < cursor) return ids[i];
            }
            return ids[ids.Count - 1];
        }
    }
}
