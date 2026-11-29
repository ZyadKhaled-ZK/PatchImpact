namespace PatchImpact.Gameplay
{
    public enum EnemyState
    {
        Idle = 0,
        Chase = 1,
        Attack = 2,
    }

    /// <summary>Tiny deterministic state machine used by the AI tests.</summary>
    public class EnemyAI
    {
        public float ChaseRange { get; set; }
        public float AttackRange { get; set; }
        public int DamagePerHit { get; set; }

        public EnemyState State { get; private set; }

        public EnemyAI()
        {
            ChaseRange = 5f;
            AttackRange = 1.5f;
            DamagePerHit = 10;
            State = EnemyState.Idle;
        }

        public EnemyState Tick(float distance)
        {
            if (distance < 0f) distance = 0f;
            if (distance <= AttackRange) State = EnemyState.Attack;
            else if (distance <= ChaseRange) State = EnemyState.Chase;
            else State = EnemyState.Idle;
            return State;
        }
    }
}
