using System.Collections.Generic;
using NUnit.Framework;
using PatchImpact.Gameplay;

namespace PatchImpact.Tests
{
    public class LootTableTests
    {
        private static LootTable BuildTable()
        {
            return new LootTable(new List<KeyValuePair<string, int>>
            {
                new KeyValuePair<string, int>("coin", 70),
                new KeyValuePair<string, int>("gem", 30),
            });
        }

        [Test]
        public void Roll_IsDeterministic()
        {
            var table = BuildTable();
            Assert.AreEqual(table.Roll(42), table.Roll(42));
        }

        [Test]
        public void Roll_ReturnsKnownItem()
        {
            var table = BuildTable();
            string item = table.Roll(7);
            Assert.IsTrue(item == "coin" || item == "gem");
        }

        [Test]
        public void Roll_Empty_ReturnsNull()
        {
            var table = new LootTable(new List<KeyValuePair<string, int>>());
            Assert.IsNull(table.Roll(1));
        }
    }
}
