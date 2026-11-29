using System;
using NUnit.Framework;
using PatchImpact.Core;

namespace PatchImpact.Tests
{
    public class DamageCalculatorTests
    {
        [Test]
        public void Compute_NoArmor_ReturnsBase()
        {
            Assert.AreEqual(10, DamageCalculator.Compute(10, 0));
        }

        [Test]
        public void Compute_HalfArmor_HalvesDamage()
        {
            Assert.AreEqual(50, DamageCalculator.Compute(100, 100));
        }

        [Test]
        public void Compute_ClampsToMinimumOne()
        {
            Assert.AreEqual(1, DamageCalculator.Compute(1, 9999));
        }

        [Test]
        public void Compute_AppliesMultiplier()
        {
            Assert.AreEqual(15, DamageCalculator.Compute(10, 0, 1.5f));
        }

        [Test]
        public void Compute_NegativeArmor_TreatedAsZero()
        {
            Assert.AreEqual(10, DamageCalculator.Compute(10, -50));
        }
    }
}
