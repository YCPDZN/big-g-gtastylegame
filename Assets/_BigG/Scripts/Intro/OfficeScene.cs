using UnityEngine;

namespace BigG
{
    /// <summary>
    /// The second scene: Josiah and Peter at the Cabinet Office, straight after the phone call. Follows Intro/OfficeScene.json,
    /// which Tools/Audio/office_scene.py writes. The game loads when it ends.
    /// </summary>
    public sealed class OfficeScene : StoryScene
    {
        [SerializeField] AudioClip doorShut;
        bool shut;

        public void ConfigureOffice(AudioClip door) => doorShut = door;

        protected override void Tick()
        {
            if (shut || time < play.door) return;
            shut = true;
            if (doorShut) effects.PlayOneShot(doorShut, 0.8f);
        }
    }
}
