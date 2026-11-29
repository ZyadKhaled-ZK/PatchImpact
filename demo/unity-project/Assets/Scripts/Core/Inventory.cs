using System;
using System.Collections.Generic;

namespace PatchImpact.Core
{
    /// <summary>Stackable inventory keyed by item id.</summary>
    public class Inventory
    {
        private readonly Dictionary<string, int> counts = new Dictionary<string, int>();
        private readonly Dictionary<string, float> weights = new Dictionary<string, float>();

        public void Add(Item item, int count = 1)
        {
            if (item == null) throw new ArgumentNullException(nameof(item));
            if (count <= 0) throw new ArgumentOutOfRangeException(nameof(count));
            int existing;
            counts.TryGetValue(item.Id, out existing);
            counts[item.Id] = existing + count;
            weights[item.Id] = item.Weight;
        }

        public bool Remove(string id, int count = 1)
        {
            if (count <= 0) throw new ArgumentOutOfRangeException(nameof(count));
            int existing;
            if (!counts.TryGetValue(id, out existing) || existing < count) return false;
            int left = existing - count;
            if (left == 0) counts.Remove(id);
            else counts[id] = left;
            return true;
        }

        public int Count(string id)
        {
            int existing;
            return counts.TryGetValue(id, out existing) ? existing : 0;
        }

        public int TotalItems
        {
            get
            {
                int total = 0;
                foreach (var pair in counts) total += pair.Value;
                return total;
            }
        }

        public float TotalWeight
        {
            get
            {
                float total = 0f;
                foreach (var pair in counts)
                {
                    float weight;
                    if (weights.TryGetValue(pair.Key, out weight)) total += weight * pair.Value;
                }
                return total;
            }
        }
    }
}
