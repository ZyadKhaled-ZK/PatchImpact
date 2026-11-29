using NUnit.Framework;
using PatchImpact.Core;
using PatchImpact.Gameplay;

namespace PatchImpact.Tests
{
    public class CombatResolverTests
    {
        [Test]
        public void ApplyDamage_WithArmor_UsesCalculator()
        {
            var health = new Health(200);
            int applied = CombatResolver.ApplyDamage(health, 100, 100);
            Assert.AreEqual(50, applied);
            Assert.AreEqual(150, health.Current);
        }

        [Test]
        public void ApplyDamage_DeadTarget_ReturnsZero()
        {
            var health = new Health(10);
            health.Damage(10);
            int applied = CombatResolver.ApplyDamage(health, 100, 0);
            Assert.AreEqual(0, applied);
        }
    }
}
