using NUnit.Framework;
using PatchImpact.Core;

namespace PatchImpact.Tests
{
    public class ScoreSystemTests
    {
        [Test]
        public void AddKill_FirstKill_AddsBase()
        {
            var score = new ScoreSystem();
            score.AddKill(10);
            Assert.AreEqual(10, score.Score);
            Assert.AreEqual(1, score.Combo);
        }

        [Test]
        public void AddKill_SecondKill_AppliesCombo()
        {
            var score = new ScoreSystem();
            score.AddKill(10);
            score.AddKill(10);
            Assert.AreEqual(30, score.Score);
        }

        [Test]
        public void AddPickup_ResetsCombo()
        {
            var score = new ScoreSystem();
            score.AddKill(10);
            score.AddPickup(5);
            Assert.AreEqual(0, score.Combo);
            Assert.AreEqual(15, score.Score);
        }

        [Test]
        public void Reset_ZeroesEverything()
        {
            var score = new ScoreSystem();
            score.AddKill(10);
            score.Reset();
            Assert.AreEqual(0, score.Score);
            Assert.AreEqual(0, score.Combo);
        }
    }
}
