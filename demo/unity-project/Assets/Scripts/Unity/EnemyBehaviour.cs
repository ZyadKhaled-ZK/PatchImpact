using UnityEngine;
using PatchImpact.Gameplay;

namespace PatchImpact.Unity
{
    /// <summary>Drives the EnemyAI state machine from Unity's Update loop.</summary>
    public class EnemyBehaviour : MonoBehaviour
    {
        [SerializeField] private float chaseRange = 5f;
        [SerializeField] private float attackRange = 1.5f;
        [SerializeField] private int damagePerHit = 10;
        [SerializeField] private Transform target;

        private readonly EnemyAI ai = new EnemyAI();

        private void Update()
        {
            float distance = target != null
                ? Vector3.Distance(transform.position, target.position)
                : float.MaxValue;
            ai.Tick(distance);
        }

        public EnemyState CurrentState { get { return ai.State; } }
    }
}
