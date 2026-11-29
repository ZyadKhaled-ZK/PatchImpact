using System;
using NUnit.Framework;
using PatchImpact.Core;

namespace PatchImpact.Tests
{
    public class HealthTests
    {
        [Test]
        public void Damage_ReducesHealth()
        {
            var health = new Health(100);
            int removed = health.Damage(30);
            Assert.AreEqual(30, removed);
            Assert.AreEqual(70, health.Current);
        }

        [Test]
        public void Damage_ClampsAtZero()
        {
            var health = new Health(10);
            int removed = health.Damage(99);
            Assert.AreEqual(10, removed);
            Assert.AreEqual(0, health.Current);
            Assert.IsTrue(health.IsDead);
        }

        [Test]
        public void Damage_Negative_Throws()
        {
            var health = new Health(10);
            Assert.Throws<ArgumentOutOfRangeException>(() => health.Damage(-1));
        }

        [Test]
        public void Heal_IncreasesHealth()
        {
            var health = new Health(100);
            health.Damage(40);
            int restored = health.Heal(15);
            Assert.AreEqual(15, restored);
            Assert.AreEqual(75, health.Current);
        }

        [Test]
        public void Heal_ClampsAtMax()
        {
            var health = new Health(100);
            health.Damage(10);
            int restored = health.Heal(500);
            Assert.AreEqual(10, restored);
            Assert.AreEqual(100, health.Current);
        }
    }
}
