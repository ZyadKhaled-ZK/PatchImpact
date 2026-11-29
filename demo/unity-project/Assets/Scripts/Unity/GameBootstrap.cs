using UnityEngine;
using PatchImpact.Core;

namespace PatchImpact.Unity
{
    /// <summary>Scene entry point; owns the score system.</summary>
    public class GameBootstrap : MonoBehaviour
    {
        [SerializeField] private int startingScore = 0;

        private readonly ScoreSystem score = new ScoreSystem();

        private void Start()
        {
            for (int i = 0; i < startingScore; i++) score.AddPickup(1);
        }

        public int Score { get { return score.Score; } }
    }
}
