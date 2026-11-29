using NUnit.Framework;
using PatchImpact.Gameplay;

namespace PatchImpact.Tests
{
    public class EnemyAITests
    {
        [Test]
        public void Tick_FarAway_IsIdle()
        {
            var ai = new EnemyAI();
            Assert.AreEqual(EnemyState.Idle, ai.Tick(50f));
        }

        [Test]
        public void Tick_InChaseRange_Chases()
        {
            var ai = new EnemyAI();
            Assert.AreEqual(EnemyState.Chase, ai.Tick(3f));
        }

        [Test]
        public void Tick_InAttackRange_Attacks()
        {
            var ai = new EnemyAI();
            Assert.AreEqual(EnemyState.Attack, ai.Tick(1f));
        }
    }
}
