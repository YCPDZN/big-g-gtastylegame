using System.Collections.Generic;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.UIElements;

namespace BigG
{
    /// <summary>
    /// In-game overlay: fade in, the district card, the radar and clock, the speedometer, the "get in"
    /// prompt, the full map, control hints, and the pause menu (PauseMenu.cs). Names, speech and chat are in CitizenOverlay.cs.
    /// </summary>
    [RequireComponent(typeof(UIDocument))]
    public sealed class GameHud : MonoBehaviour
    {
        const float RadarSize = 250f;
        const float RadarZoom = 0.55f;   // radar pixels per map pixel; the map is 2 px a metre

        [SerializeField] PlayerController player;
        [SerializeField] AudioSource ambience;
        [SerializeField] AudioSource effects;
        [SerializeField] AudioClip moveSound;
        [SerializeField] AudioClip selectSound;
        [SerializeField, Range(0f, 1f)] float ambienceLevel = 0.5f;
        [Tooltip("The city's map. Left empty, the one in Hud.uss is used.")]
        [SerializeField] Texture2D mapImage;
        [SerializeField] string mapTitle = "LUNDOWN";
        [SerializeField] string mapCredit = "";

        VisualElement root, fader, pausePage, card, radarMap, radarPlayer, north, speedo, prompt, talkPrompt, bigMap, bigMapFrame, bigMapPlayer;
        Label street, city, district, clock, speed, carName, promptText, talkText;
        PauseMenu menu;
        CitizenOverlay people;
        bool paused, leaving, mapOpen;
        string shownDistrict, shownStreet;
        float districtTimer, cardTimer;
        Vector2 mapMin, mapMax;
        float mapScale = 2f;

        // A big city's radar map comes in squares, and only the few round the player are kept.
        const string MapFolder = "London/Map/";
        readonly Dictionary<(int, int), VisualElement> mapTiles = new Dictionary<(int, int), VisualElement>();
        readonly List<(int, int)> stale = new List<(int, int)>();
        float mapTile;

        public void Configure(PlayerController controller, AudioSource ambienceSource, AudioSource effectsSource, AudioClip move, AudioClip select)
        {
            player = controller;
            ambience = ambienceSource;
            effects = effectsSource;
            moveSound = move;
            selectSound = select;
        }

        /// <summary>The picture the radar and the full map show, the title over it, and who to thank for the data.</summary>
        public void UseMap(Texture2D image, string title, string credit)
        {
            mapImage = image;
            mapTitle = title;
            mapCredit = credit;
        }

        void OnEnable()
        {
            root = GetComponent<UIDocument>().rootVisualElement.Q("root");
            fader = root.Q("fader");
            pausePage = root.Q("pause");
            card = root.Q("location");
            street = root.Q<Label>("location-street");
            city = root.Q<Label>("location-city");
            radarMap = root.Q("radar-map");
            radarPlayer = root.Q("radar-player");
            north = root.Q("radar-north");
            district = root.Q<Label>("district");
            clock = root.Q<Label>("clock");
            speedo = root.Q("speedo");
            speed = root.Q<Label>("speed");
            carName = root.Q<Label>("car-name");
            prompt = root.Q("prompt");
            promptText = root.Q<Label>("prompt-text");
            talkPrompt = root.Q("talk-prompt");
            talkText = root.Q<Label>("talk-text");
            talkText.enableRichText = false;
            bigMap = root.Q("bigmap");
            bigMapFrame = root.Q("bigmap-frame");
            bigMapPlayer = root.Q("bigmap-player");

            menu = new PauseMenu(root, () => SetPaused(false), Leave, choice => effects.PlayOneShot(choice ? selectSound : moveSound));
            people = new CitizenOverlay(root);
            root.RegisterCallback<NavigationMoveEvent>(OnMove, TrickleDown.TrickleDown);

            fader.RemoveFromClassList("fader--clear");
            root.schedule.Execute(() => fader.AddToClassList("fader--clear")).ExecuteLater(200);
            cardTimer = -1.4f;   // the first card waits for the fade
            var help = root.Q("controls");
            help.AddToClassList("controls--on");
            root.schedule.Execute(() => help.RemoveFromClassList("controls--on")).ExecuteLater(12000);

            GameSettings.Changed += ApplyVolumes;
            ApplyVolumes();
            ambience.Play();
            SetPaused(false, silent: true);
        }

        void Start()
        {
            if (!City.Instance) return;
            CityData data = City.Instance.Data;
            mapMin = data.MapMin;
            mapMax = data.MapMax;
            mapScale = data.map.scale;
            mapTile = data.map.tile;
            radarMap.style.width = (mapMax.x - mapMin.x) * mapScale * RadarZoom;
            radarMap.style.height = (mapMax.y - mapMin.y) * mapScale * RadarZoom;

            // The full map keeps the picture's proportions.
            bigMapFrame.style.width = 1010f * (mapMax.x - mapMin.x) / (mapMax.y - mapMin.y);
            root.Q<Label>("bigmap-title").text = mapTitle;
            root.Q<Label>("bigmap-credit").text = mapCredit;
            if (mapImage)
            {
                radarMap.style.backgroundImage = mapTile > 0f ? new StyleBackground(StyleKeyword.None) : new StyleBackground(mapImage);
                root.Q("bigmap-image").style.backgroundImage = new StyleBackground(mapImage);
            }

            // Landmarks on the big map.
            VisualElement labels = root.Q("bigmap-labels");
            var taken = new List<Rect>();
            foreach (CityData.PlaceData place in data.places)
            {
                if (place.minor) continue;
                var label = new Label(place.name) { pickingMode = PickingMode.Ignore };
                label.AddToClassList("bigmap__label");
                Vector2 at = BigMapPoint(new Vector3(place.p[0], 0f, place.p[1]));
                if (mapTile > 0f)
                {
                    // Names that would land on top of each other: first come, first served.
                    var space = new Rect(at.x - place.name.Length * 4.2f, at.y - 10f, place.name.Length * 8.4f, 20f);
                    if (taken.Exists(t => t.Overlaps(space))) continue;
                    taken.Add(space);
                }
                label.style.left = at.x;
                label.style.top = at.y;
                labels.Add(label);
            }
        }

        void OnDisable()
        {
            GameSettings.Changed -= ApplyVolumes;
            people?.Close();
            Time.timeScale = 1f;
            AudioListener.pause = false;
        }

        void Update()
        {
            if (leaving) return;
            if (player.Input.PausePressed)
            {
                if (mapOpen) ToggleMap();
                else if (!paused) SetPaused(true);
                else if (!menu.Back()) SetPaused(false);
            }
            if (paused)
            {
                menu.KeepFocus();
                return;
            }
            if (player.Input.MapPressed) ToggleMap();

            ambience.volume = ambienceLevel * GameSettings.EffectsGain * Mathf.Lerp(0.12f, 1f, Weather.Rain);
            UpdateRadar();
            UpdateDistrict();

            int minutes = Mathf.FloorToInt(DayNight.Hour * 60f);
            clock.text = $"{minutes / 60:00}:{minutes % 60:00}";

            VehicleController car = player.Vehicle;
            speedo.EnableInClassList("speedo--on", car);
            if (car)
            {
                speed.text = Mathf.RoundToInt(Mathf.Abs(car.ForwardSpeed) * 2.237f).ToString();
                carName.text = car.DisplayName;
            }
            bool offer = player.Nearby && !car;
            prompt.EnableInClassList("prompt--on", offer || (car && car.Velocity.magnitude < 3f));
            promptText.text = car ? "Get out" : player.Nearby ? $"Get in the {player.Nearby.DisplayName.ToLowerInvariant()}" : promptText.text;

            CitizenAgent near = !car && CitizenCrowd.Instance ? CitizenCrowd.Instance.Nearest(player.Position, 2.8f) : null;
            bool chat = near && !near.Talking;
            talkPrompt.EnableInClassList("prompt--on", chat);
            if (chat) talkText.text = $"Talk to {near.Citizen.name}";
            if (chat && player.Input.TalkPressed) CitizenCrowd.Instance.Talk(near);
            people.Update();
        }

        void UpdateRadar()
        {
            Camera view = Camera.main;
            float yaw = view ? view.transform.eulerAngles.y : 0f;
            Vector3 at = player.Position;
            float px = (at.x - mapMin.x) * mapScale * RadarZoom, py = (mapMax.y - at.z) * mapScale * RadarZoom;
            radarMap.style.left = RadarSize * 0.5f - px;
            radarMap.style.top = RadarSize * 0.5f - py;
            radarMap.style.transformOrigin = new TransformOrigin(new Length(px, LengthUnit.Pixel), new Length(py, LengthUnit.Pixel));
            radarMap.style.rotate = new Rotate(new Angle(-yaw, AngleUnit.Degree));
            if (mapTile > 0f) LayTiles(at);

            float facing = player.Vehicle ? player.Vehicle.transform.eulerAngles.y : player.transform.eulerAngles.y;
            radarPlayer.style.rotate = new Rotate(new Angle(facing - yaw, AngleUnit.Degree));

            // North sits on the rim, swinging round as you turn.
            float a = -yaw * Mathf.Deg2Rad;
            const float centre = 127f;   // inside the ring's 4 px border
            north.style.left = centre + Mathf.Sin(a) * centre;
            north.style.top = centre - Mathf.Cos(a) * centre;

            if (mapOpen)
            {
                Vector2 p = BigMapPoint(at);
                bigMapPlayer.style.left = p.x;
                bigMapPlayer.style.top = p.y;
                bigMapPlayer.style.rotate = new Rotate(new Angle(facing, AngleUnit.Degree));
            }
        }

        /// <summary>Has the squares of map that the radar can see, and lets the others go.</summary>
        void LayTiles(Vector3 at)
        {
            float reach = RadarSize * 0.75f / (mapScale * RadarZoom), pixels = mapTile * mapScale * RadarZoom;
            int x0 = Mathf.FloorToInt((at.x - reach - mapMin.x) / mapTile), x1 = Mathf.FloorToInt((at.x + reach - mapMin.x) / mapTile);
            int z0 = Mathf.FloorToInt((at.z - reach - mapMin.y) / mapTile), z1 = Mathf.FloorToInt((at.z + reach - mapMin.y) / mapTile);
            for (int x = x0; x <= x1; x++)
                for (int z = z0; z <= z1; z++)
                {
                    if (mapTiles.ContainsKey((x, z))) continue;
                    var square = new VisualElement { pickingMode = PickingMode.Ignore };
                    square.style.position = Position.Absolute;
                    square.style.left = x * pixels;
                    square.style.top = (mapMax.y - mapMin.y) * mapScale * RadarZoom - (z + 1) * pixels;
                    square.style.width = square.style.height = pixels + 0.6f;      // no hairline between two
                    radarMap.Add(square);
                    mapTiles[(x, z)] = square;
                    ResourceRequest request = Resources.LoadAsync<Texture2D>($"{MapFolder}m_{x}_{z}");
                    request.completed += _ =>
                    {
                        if (request.asset is Texture2D picture && square.parent != null) square.style.backgroundImage = new StyleBackground(picture);
                    };
                }
            stale.Clear();
            foreach ((int x, int z) in mapTiles.Keys) if (x < x0 - 1 || x > x1 + 1 || z < z0 - 1 || z > z1 + 1) stale.Add((x, z));
            foreach ((int, int) key in stale)
            {
                Texture2D picture = mapTiles[key].style.backgroundImage.value.texture;
                mapTiles[key].RemoveFromHierarchy();
                mapTiles.Remove(key);
                if (picture) Resources.UnloadAsset(picture);
            }
        }

        Vector2 BigMapPoint(Vector3 at)
        {
            float w = bigMapFrame.resolvedStyle.width > 0f ? bigMapFrame.resolvedStyle.width : 1520f;
            float h = bigMapFrame.resolvedStyle.height > 0f ? bigMapFrame.resolvedStyle.height : 1010f;
            return new Vector2((at.x - mapMin.x) / (mapMax.x - mapMin.x) * w, (mapMax.y - at.z) / (mapMax.y - mapMin.y) * h);
        }

        void UpdateDistrict()
        {
            cardTimer += Time.deltaTime;
            if (cardTimer > 5.5f) card.RemoveFromClassList("location--on");
            districtTimer -= Time.deltaTime;
            if (districtTimer > 0f || !City.Instance || cardTimer < 0f) return;
            districtTimer = 0.5f;
            // The street name sits under the radar all the time; the big card comes up for a new district,
            // or for a new street once the last card has gone.
            string name = City.Instance.Data.DistrictAt(player.Position) ?? "London";
            string road = City.Instance.Data.StreetAt(player.Position);
            district.text = road ?? name;
            bool newStreet = road != null && road != shownStreet && cardTimer > 9f;
            if (name == shownDistrict && !newStreet) return;
            shownDistrict = name;
            shownStreet = road;
            street.text = road != null && road != name ? road : "";
            city.text = name;
            card.AddToClassList("location--on");
            cardTimer = 0f;
        }

        void ToggleMap()
        {
            mapOpen = !mapOpen;
            bigMap.EnableInClassList("bigmap--open", mapOpen);
            effects.PlayOneShot(mapOpen ? selectSound : moveSound);
        }

        void OnApplicationFocus(bool focused)
        {
            if (!focused && !paused && !leaving && root != null) SetPaused(true, silent: true);
        }

        void SetPaused(bool pause, bool silent = false)
        {
            paused = pause;
            Time.timeScale = pause ? 0f : 1f;
            AudioListener.pause = pause;
            effects.ignoreListenerPause = true;
            pausePage.EnableInClassList("pause--open", pause);
            UnityEngine.Cursor.lockState = pause ? CursorLockMode.None : CursorLockMode.Locked;
            UnityEngine.Cursor.visible = pause;
            if (pause) menu.Open();
            if (!silent) effects.PlayOneShot(selectSound);
        }

        void OnMove(NavigationMoveEvent evt)
        {
            if (paused && !leaving && evt.direction == NavigationMoveEvent.Direction.Up) menu.Move(-1);
            else if (paused && !leaving && evt.direction == NavigationMoveEvent.Direction.Down) menu.Move(1);
            evt.StopPropagation();
            root.focusController.IgnoreEvent(evt);
        }

        void Leave(string scene)
        {
            if (leaving) return;
            leaving = true;
            fader.RemoveFromClassList("fader--clear");
            root.schedule.Execute(() => SceneManager.LoadScene(scene)).ExecuteLater(900);
        }

        void ApplyVolumes()
        {
            ambience.volume = ambienceLevel * GameSettings.EffectsGain;
            effects.volume = GameSettings.EffectsGain;
        }
    }
}
