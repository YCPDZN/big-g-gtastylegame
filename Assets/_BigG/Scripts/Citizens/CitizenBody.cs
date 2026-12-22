using System.Collections.Generic;
using UnityEngine;

namespace BigG
{
    /// <summary>The model: plays the animations and wears the clothes. On the prefabs CitizenBuilder.cs makes.</summary>
    public sealed class CitizenBody : MonoBehaviour
    {
        static readonly int SpeedId = Animator.StringToHash("Speed");
        static readonly int FightingId = Animator.StringToHash("Fighting");

        [SerializeField] Animator animator;
        [SerializeField] Renderer[] skins;

        Wardrobe.Outfit outfit;

        public void Configure(Animator bodyAnimator, Renderer[] renderers)
        {
            animator = bodyAnimator;
            skins = renderers;
        }

        public static CitizenBody Make(CitizenLibrary.Body body, Transform parent)
        {
            GameObject made = Instantiate(body.prefab, parent, false);
            return made.GetComponent<CitizenBody>();
        }

        public void Dress(CitizenLibrary library, CitizenLibrary.Body body, int[] colours)
        {
            Wardrobe.Outfit next = Wardrobe.Take(library, body, colours);
            Wardrobe.Return(outfit);
            outfit = next;
            foreach (Renderer skin in skins) skin.sharedMaterial = outfit.Material;
        }

        void OnDestroy() => Wardrobe.Return(outfit);

        /// <summary>Metres a second along the ground. The clips are blended to suit.</summary>
        public float Speed { set => animator.SetFloat(SpeedId, value); }
        public bool Fighting { set => animator.SetBool(FightingId, value); }

        /// <summary>Plays a clip by name. Loops (Talk, Phone, Dance, Cower) last until Rest; everything else goes back by itself.</summary>
        public void Play(string clip, float fade = 0.15f) => animator.CrossFadeInFixedTime(clip, fade, 0, 0f);
        public void Rest(float fade = 0.25f) => animator.CrossFadeInFixedTime("Move", fade, 0);
    }

    /// <summary>
    /// The clothes. A body's texture has its clothes in grey, and a second texture says which piece is which; an outfit is the two put
    /// together in the chosen colours, painted once on the graphics card and then used like any other texture. People dressed alike
    /// share one. The story characters have their own textures and never come near this.
    /// </summary>
    public static class Wardrobe
    {
        static readonly int BaseMapId = Shader.PropertyToID("_BaseMap"), MainTexId = Shader.PropertyToID("_MainTex"), AttireId = Shader.PropertyToID("_Attire");
        static readonly int[] TintIds = { Shader.PropertyToID("_Jacket"), Shader.PropertyToID("_Trousers"), Shader.PropertyToID("_Shirt"), Shader.PropertyToID("_Tie") };

        public sealed class Outfit
        {
            internal string Key;
            internal RenderTexture Paint;
            internal int Users;
            internal CitizenLibrary Library;
            internal CitizenLibrary.Body Body;
            internal int[] Colours;
            public Material Material { get; internal set; }
        }

        static readonly Dictionary<string, Outfit> outfits = new Dictionary<string, Outfit>();
        static Material brush;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void Reset()
        {
            outfits.Clear();
            brush = null;
        }

        public static Outfit Take(CitizenLibrary library, CitizenLibrary.Body body, int[] colours)
        {
            string key = body.key + ":" + string.Join(",", colours);
            if (!outfits.TryGetValue(key, out Outfit outfit))
            {
                int size = body.baseColour.width;
                outfit = new Outfit { Key = key, Library = library, Body = body, Colours = (int[])colours.Clone() };
                outfit.Paint = new RenderTexture(size, size, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.sRGB)
                {
                    name = key, useMipMap = true, autoGenerateMips = false, anisoLevel = 8, filterMode = FilterMode.Trilinear, wrapMode = TextureWrapMode.Repeat
                };
                outfit.Material = new Material(body.material) { name = key };
                outfit.Material.SetTexture(BaseMapId, outfit.Paint);
                PaintOn(outfit);
                outfits[key] = outfit;
            }
            outfit.Users++;
            return outfit;
        }

        public static void Return(Outfit outfit)
        {
            if (outfit == null || --outfit.Users > 0) return;
            outfits.Remove(outfit.Key);
            if (outfit.Paint) outfit.Paint.Release();
            Object.Destroy(outfit.Paint);
            Object.Destroy(outfit.Material);
        }

        /// <summary>The graphics card forgets painted textures if it is reset (some machines do it when they wake). Paints them again.</summary>
        public static void Check()
        {
            foreach (Outfit outfit in outfits.Values) if (outfit.Paint && !outfit.Paint.IsCreated()) PaintOn(outfit);
        }

        static void PaintOn(Outfit outfit)
        {
            if (!brush) brush = new Material(Resources.Load<Shader>("CitizenAttire"));
            brush.SetTexture(AttireId, outfit.Body.attire);
            for (int i = 0; i < TintIds.Length; i++) brush.SetColor(TintIds[i], outfit.Library.Colour(outfit.Body, (Garment)i, outfit.Colours[i]));
            RenderTexture before = RenderTexture.active;
            Graphics.Blit(outfit.Body.baseColour, outfit.Paint, brush, 0);
            RenderTexture.active = before;
            outfit.Paint.GenerateMips();
        }
    }
}
