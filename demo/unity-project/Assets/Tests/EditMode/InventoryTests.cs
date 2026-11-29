using System;
using NUnit.Framework;
using PatchImpact.Core;

namespace PatchImpact.Tests
{
    public class InventoryTests
    {
        [Test]
        public void Add_IncreasesCount()
        {
            var inventory = new Inventory();
            inventory.Add(new Item("potion", 0.5f));
            Assert.AreEqual(1, inventory.Count("potion"));
            Assert.AreEqual(1, inventory.TotalItems);
        }

        [Test]
        public void Add_StacksSameItem()
        {
            var inventory = new Inventory();
            inventory.Add(new Item("potion", 0.5f), 2);
            inventory.Add(new Item("potion", 0.5f), 3);
            Assert.AreEqual(5, inventory.Count("potion"));
        }

        [Test]
        public void Remove_DecreasesCount()
        {
            var inventory = new Inventory();
            inventory.Add(new Item("potion", 0.5f), 3);
            Assert.IsTrue(inventory.Remove("potion", 2));
            Assert.AreEqual(1, inventory.Count("potion"));
        }

        [Test]
        public void Remove_MoreThanAvailable_ReturnsFalse()
        {
            var inventory = new Inventory();
            inventory.Add(new Item("potion", 0.5f), 1);
            Assert.IsFalse(inventory.Remove("potion", 5));
            Assert.AreEqual(1, inventory.Count("potion"));
        }

        [Test]
        public void TotalWeight_SumsAllStacks()
        {
            var inventory = new Inventory();
            inventory.Add(new Item("potion", 0.5f), 3);
            inventory.Add(new Item("sword", 2f), 1);
            Assert.AreEqual(3.5f, inventory.TotalWeight, 0.001f);
        }
    }
}
