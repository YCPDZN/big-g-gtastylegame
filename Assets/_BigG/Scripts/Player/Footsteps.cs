using UnityEngine;

namespace BigG
{
    /// <summary>Plays a wet footstep each time a foot lands. In both gaits the left lands at 0 and the right at half way.</summary>
    public sealed class Footsteps : MonoBehaviour
    {
        static readonly int MoveState = Animator.StringToHash("Move");

        [SerializeField] Animator animator;
        [SerializeField] PlayerController player;
        [SerializeField] AudioSource source;
        [SerializeField] AudioClip[] steps;

        int lastHalf = -1;
        int lastClip;

        public void Configure(Animator characterAnimator, PlayerController controller, AudioSource output, AudioClip[] clips)
        {
            animator = characterAnimator;
            player = controller;
            source = output;
            steps = clips;
        }

        void Update()
        {
            AnimatorStateInfo state = animator.GetCurrentAnimatorStateInfo(0);
            if (state.shortNameHash != MoveState || player.Speed < 0.3f)
            {
                lastHalf = -1;
                return;
            }
            int half = Mathf.FloorToInt(state.normalizedTime * 2f);
            if (half == lastHalf) return;
            lastHalf = half;

            lastClip = (lastClip + Random.Range(1, steps.Length)) % steps.Length;   // never the same one twice
            float effort = Mathf.InverseLerp(0f, player.RunSpeed, player.Speed);
            source.pitch = Random.Range(0.93f, 1.07f);
            source.PlayOneShot(steps[lastClip], Mathf.Lerp(0.25f, 0.7f, effort) * GameSettings.EffectsGain);
        }
    }
}
