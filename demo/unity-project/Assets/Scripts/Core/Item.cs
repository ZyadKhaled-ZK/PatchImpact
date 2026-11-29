using System;

namespace PatchImpact.Core
{
    public class Item
    {
        public Item(string id, float weight)
        {
            if (string.IsNullOrEmpty(id)) throw new ArgumentException("id required", nameof(id));
            if (weight < 0f) throw new ArgumentOutOfRangeException(nameof(weight));
            Id = id;
            Weight = weight;
        }

        public string Id { get; private set; }
        public float Weight { get; private set; }
    }
}
