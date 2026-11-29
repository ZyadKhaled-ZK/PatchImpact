using UnityEngine;
using PatchImpact.Core;
using PatchImpact.Gameplay;

namespace PatchImpact.Unity
{
    /// <summary>Thin MonoBehaviour wrapper around the pure C# Health/CombatResolver model.</summary>
    public class PlayerHealthBehaviour : MonoBehaviour
    {
        [SerializeField] private int maxHealth = 100;
        [SerializeField] private int armor = 0;

        private Health health;

        private void Awake()
        {
            health = new Health(maxHealth);
        }

        public int CurrentHealth
        {
            get { return health != null ? health.Current : maxHealth; }
        }

        public void TakeDamage(int amount)
        {
            if (health == null) health = new Health(maxHealth);
            CombatResolver.ApplyDamage(health, amount, armor);
        }
    }
}
