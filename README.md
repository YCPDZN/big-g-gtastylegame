# BIG G

Unity 6000.6.7f1, URP, UI Toolkit, Input System.

An open world set in the real **London**: Westminster, **Soho, the West End** and Holborn, **the City and the East End**
(St Paul's, Cannon Street, the Tower of London, Aldgate, Whitechapel), the South Bank, and **Lambeth, Kennington, Stockwell and
Brixton**. The streets, building outlines, river, parks and bus stops come from OpenStreetMap, so the way from Big Ben to
Electric Avenue is the real one. It has traffic that stops
at the lights, red buses, parked cars you can get into, a day and night cycle, and rain
that comes and goes. **Citizens** live in it: characters you make yourself, who behave like the other players of an
online game.

![Big Ben from Parliament Square](Docs/Screenshots/westminster_parliament_square.jpg)
![Dusk from Westminster Bridge](Docs/Screenshots/westminster_dusk.jpg)
![Whitehall](Docs/Screenshots/westminster_whitehall.jpg)
![Over the river](Docs/Screenshots/westminster_aerial.jpg)
![Soho, Electric Avenue, St Paul's and Tower Bridge](Docs/Screenshots/london_preview.jpg)

*These are offline Cycles renders of the game's own assets (`Tools/Blender/render_westminster.py`), not captures
from the Unity player. The last picture is a plainer preview of the new districts. In game the lighting comes from URP, so it looks different.*

## Open it
1. Unity Hub > Add > Add project from disk > pick this folder.
2. The first import takes a few minutes. The project then builds its own scenes and opens **MainMenu**.
   When the world changes version (see `Settings/World.version`) it builds the new world on its own.
3. Press Play, then New Game. It opens with two scenes, the train and the office (about 75 and 65 seconds); press any key twice to skip each one.

## Controls
| | Keyboard and mouse | Gamepad |
|---|---|---|
| Walk / look | WASD, mouse | left stick, right stick |
| Run (hold to sprint) | Shift | A / Cross |
| Jump | Space | X / Square |
| Get in or out of a car | F | Y / Triangle |
| Drive | W / S, A / D | right trigger / left trigger, left stick |
| Handbrake, horn | Space, H | right bumper, left stick press |
| Talk to a Citizen | E | D-pad up |
| Map | M | View / Select |
| Skip an hour | T | |
| Pause, save, load | Esc | Start |

## Saving
**The game never saves by itself.** Press Esc, then **Save Game**, and pick one of three slots. Saving over a slot asks first.
It keeps where you are, which way you are facing, the car you are in, the time, the weather, and how all the Citizens stand
with each other and with you. **Continue** on the main menu loads your latest save and puts you back on that spot, with no intro.
**Load Game**, there and on the pause menu, picks any of them. Story scenes can't be saved.

The files are `save1.json` to `save3.json` in Unity's persistent data folder (on Windows
`%userprofile%\AppData\LocalLow\<company>\<product>`).

## Citizens
**Main menu > Citizens** lists who lives in the city and is where you make more, up to 100. Choose a name, a model (Gareth, Peter
or Josiah), the colours of what they wear and their temperament, and say something about them if you like: *"Shy, loves trains"* changes how
they behave and what they say. Only the Citizens change colour. They have their own copies of the models, so the three characters in the
story stay as they are. **Nobody lives there until you make them.** (The 40 ready-made ones of earlier versions are gone. Any you made
yourself are kept, and the first time you change the list the old file is put by as `citizens.old.json`.) The passers-by have no names. The list is kept in `citizens.json`, which is written
when you save, add or delete a Citizen on that page.

![Citizens in colours of their own](Docs/Screenshots/citizens.jpg)

*The three models in six outfits, rendered in Blender.*

- They explore the city, chat, race, dance, spar, make friends and enemies, gain levels, found guilds and go to war.
- Those who look for trouble attack passers-by. Those who keep the peace step in.
- **They never attack Big G.** A fight can only be between a `StreetPerson` and another, and the player isn't one. Run them over and
  they like you less, and that is all.
- Stop and talk to one a few times and they count you as a friend.
- **Esc > Citizens** shows guilds, wars, your friends and the latest news.

The behaviour started as the residents of NOSTRAVECTOR, with that game's story taken out.

**Adding a model** (the women, for instance): give it the skeleton and clips with `Tools/Blender/citizens.py`, its colour mask with
`citizen_attire.py`, add an entry to `CitizenBodies` in `Editor/CitizenBuilder.cs` with `female = true`, and change `CitizensVersion`.
The menu, the crowd and the names pick it up from there.

## What is where in the city
The origin is Big Ben, +x is east, +z is north and one unit is a metre.

- **Modelled by hand** over their real footprints: the Elizabeth Tower (96 m) and the rest of the
  Palace of Westminster, Westminster Abbey, the Cenotaph, 10 Downing Street, the Horse Guards clock turret, Admiralty Arch,
  Nelson's Column, the National Gallery portico, the Duke of York Column, Buckingham Palace and the Victoria Memorial,
  the London Eye, Westminster and Lambeth bridges, the Hungerford railway bridge, St John's Smith Square, the footbridge in
  St James's Park, and the statues of Parliament Square.
- **Everything else** is the real outline at its mapped height, with a facade chosen to suit the building.
- **The new districts** have three things made by hand: Tower Bridge, the Tower of London's battlements, and Eros with the screens at
  Piccadilly Circus. St Paul's, the Shard, the Gherkin and the rest are built up from the parts that are mapped.
- The clock hands show the time in the game, and the London Eye turns once every half hour.

### How it stays fast
Westminster is in the scene. The rest comes in 300 m squares that `Scripts/World/CityCells.cs` loads round the player:

- **Within about 350 m**: full detail. There are 268 squares, and about 8 of them are loaded at once (never more than about a dozen), some 110,000 triangles. Files are read and unpacked on other
  threads. Lamps, signals, benches and trees are reused rather than made anew.
- **Out to 2.1 km**, where the haze takes over: the rest as one cheap mesh each, with one material, no shadows and no colliders. About 160 squares and 310,000
  triangles, before Unity leaves out what is behind you.
- **Westminster** is swapped for its own cheap version once you are 560 m away from it.
- Traffic, passers-by, street lights and the radar only look at what is near.

The distances are constants at the top of `CityCells.cs`. If a machine struggles, bring `NearIn` and `FarIn` down.

If a scene ever gets into a mess, use **BIG G > Rebuild All Scenes**. It replaces the generated scenes and materials.

## Where things are (`Assets/_BigG`)
| What | Where |
|---|---|
| Menu layout, look | `UI/MainMenu.uxml`, `UI/MainMenu.uss` |
| In-game overlay: radar, district card, speedometer, map, pause | `UI/Hud.uxml`, `UI/Hud.uss`, `Scripts/World/GameHud.cs` |
| On foot, at the wheel, camera, footsteps | `Scripts/Player` (tune the numbers on *Player* and *Player Camera*) |
| Foot IK, leaning into turns, head look | `Scripts/Player/ProceduralRig.cs` |
| Cars: arcade raycast physics, lights, engine sound | `Scripts/Vehicles/VehicleController.cs` |
| Traffic: lanes, lights, parked cars | `Scripts/Vehicles/TrafficAgent.cs`, `TrafficSystem.cs` |
| Citizens: who they are, guilds and feuds, what they do, what they say | `Scripts/Citizens` (`Citizen`, `Society`, `CitizenCrowd` and `CitizenAgent`, `Resources/CitizenLines.json`) |
| Citizens: models, clothes, colours | `Characters/Citizens`, `CitizenLibrary.cs` (the palette), `CitizenBody.cs`, `Editor/CitizenBuilder.cs` |
| Citizens: menu pages, names and chat on screen | `Scripts/Menu/MainMenuController.Citizens.cs`, `Scripts/World/CitizenOverlay.cs` |
| Saving | `Scripts/Core/SaveGame.cs`, `GameState.cs`, `Scripts/World/PauseMenu.cs` |
| Passers-by, walking routes, fighting | `Scripts/People` |
| Time of day, weather, street lights | `Scripts/World/DayNight.cs`, `Weather.cs`, `StreetLightPool.cs` |
| City data (lanes, pavements, parking, streets, districts, props) | `Environment/London/London.json`, read by `Scripts/World/CityData.cs` |
| The city beyond Westminster: loading it, its files | `Scripts/World/CityCells.cs`, `CellFile.cs`, `Resources/London` |
| Clock hands, the London Eye | `Scripts/World/GreatClock.cs`, `SlowTurn.cs` |
| Story scenes: the player, the words, times and camera shots | `Scripts/Intro/StoryScene.cs`, `TrainIntro.cs`, `OfficeScene.cs`, `Intro/TrainIntro.json`, `Intro/OfficeScene.json` |
| Story scenes: voices and sounds, look, characters, sets | `Intro`, `UI/TrainIntro.*`, `UI/OfficeScene.uxml`, `Characters/Gareth`, `Josiah`, `Peter`, `Environment/Train`, `Office` |
| Codex: who's who, and the disclaimer | `Scripts/Menu/Codex.cs`, portraits in `UI` |
| Scene building | `Editor/TrainIntroBuilder.cs`, `OfficeSceneBuilder.cs`, `WestminsterBuilder.cs`, `LondonBuilder.cs`, `MenuSceneBuilder.cs`, `CitizenBuilder.cs`, `OpenWorldBuilder.cs`, `StreetSceneBuilder.cs` |
| Big G (rigged, 64k triangles, 4K maps) | `Characters/BigG` |
| Westminster, its landmarks and props | `Environment/Westminster` |
| Cars and buses | `Vehicles` |
| The first, made-up city (Lundown) | `Environment/City`, `Scenes/Lundown.unity`, **BIG G > Rebuild Old Lundown** |
| Thames set (bridge, palace, wheel, City, phone box) | `Environment/Harbour` |
| Threadneedless Street | `Environment/Street` |
| Music and sounds | `Audio` |

## The story so far
All of it is on 22 December 2026, and all of it is fiction.

1. **The train intro.** Gareth Williams is on the train to Charing Cross when Josiah Richards, the Cabinet Secretary, rings: there
   is a conspiracy against the Prime Minister, and as civil servants they can't be seen to get involved.
2. **The office.** At 70 Whitehall, Josiah tells Peter Chambers that the country has had enough turmoil: earlier in the month
   Elizabeth Sterling, then the Labour Prime Minister, declared the metaphysical deficit. Mariah Banu, who had the job before
   Sterling, is Prime Minister again, and somebody wants her gone.

- **Your own voices:** put them in `Intro/Resources/MyVoices` under the line's number, `01.mp3` to `29.mp3` (WAV and OGG work
  too), and press Play. They can be any length: the scene stretches to fit, and Josiah is put on the phone for you on the train.
  The words to record are in `Voice script.txt` in the same folder. All 29 are recorded; take one away and that
  line goes back to a computer voice.
- **Lip sync:** `Scripts/Intro/LipSync.cs` works out each mouth from the words in the JSON files and the recording, so
  it follows any voice that says those words. English only.
- **Words, times and cameras** are in `TrainIntro.json` and `OfficeScene.json`. `Tools/Audio/train_intro.py` and
  `office_scene.py` write them, so change them there if you mean to run those again.
- **No intro:** clear *Intro Scene* on the *Main Menu* object in the menu scene.
- **BIG G > Rebuild Story Scenes** makes both scenes again.

![Gareth on the train](Docs/Screenshots/intro_gareth.jpg)
![Josiah and Peter at the Cabinet Office](Docs/Screenshots/intro_office.jpg)

## Big G's animation
The clips are made by `Tools/Blender/bigg_moves.py` from a gait model, with two-bone IK baked to keyframes:
Idle, Walk (1.5 m/s), Run (4.8 m/s), Sprint (7 m/s), Jump, Fall, Land and Drive. The left foot lands at the start of
every loop, so the gaits blend without the feet sliding. In game, `ProceduralRig` plants his feet on kerbs and
slopes, drops his hips to reach the lower foot, leans him into turns and turns his head where the camera looks.

![Before and after](Docs/Screenshots/animation_before_after.png)

## Tools (Blender 4.5, or the `bpy` package)
Everything in the city is generated, and can be generated again:

| Script | Makes |
|---|---|
| `Tools/Textures/westminster_textures.py` | stone, gothic and other facades, the clock dial, the street name plates |
| `Tools/Blender/westminster_data.json` | the map data everything is built from (see Credits) |
| `Tools/Blender/westminster_plan.py` | roads, junctions, lanes, pavements, bridges, props, the map (needs `shapely`, `numpy`, `Pillow`) |
| `Tools/Blender/westminster_city.py -- <root> [--blend out.blend]` | `Westminster.fbx`, its landmarks and props, `Westminster.json`, `UI/Map_Westminster.png` (that map is no longer used in the game) |
| `Tools/London/london_data.py` | `london_data.json.gz`: the map of the rest of London (needs `pyarrow`, and the internet) |
| `Tools/London/london_plan.py` | its streets, lanes, lights, pavements and props: `London.json`, the big map and the radar's squares (needs `shapely`, `scipy`, `Pillow`) |
| `Tools/London/london_build.py` | the squares in `Resources/London`, the river, and the picture that far-off buildings are painted from (also needs `mapbox_earcut`) |
| `Tools/Blender/bus.py -- <root>` | `Vehicles/Bus.fbx` |
| `Tools/Blender/render_westminster.py -- <root> <city.blend> <out> <shot...>` | the screenshots above |
| `Tools/Textures/city_textures.py <root>` | facade, shopfront, ground and tree textures in `Textures/City` |
| `Tools/Blender/lundown_plan.py` | the street plan: roads, blocks, buildings, lanes, pavements, props (pure Python) |
| `Tools/Blender/lundown_city.py -- <root> [--blend out.blend]` | `Lundown.fbx`, `Lundown_Props.fbx`, `Lundown.json`, `UI/Map.png` |
| `Tools/Blender/vehicles.py -- <root>` | `Vehicles/Vehicles.fbx` |
| `Tools/Blender/street_alleys.py -- <root>` | cuts the alleys through Threadneedless Street's terraces |
| `Tools/Blender/bigg_moves.py -- <root>` | Big G's locomotion clips, written into `BigG.fbx` |
| `Tools/Blender/citizens.py <root>` | the Citizens' models: lighter copies of the three characters with 18 clips each (needs `bpy`) |
| `Tools/Blender/citizen_attire.py <root>` | their textures: clothes in grey, and which piece is which |
| `Tools/Audio/train_intro.py <root>` | the intro's voices, sounds and `TrainIntro.json` (needs `numpy`, `scipy`, `soundfile`) |
| `Tools/Textures/train_textures.py <root>` | seat fabric, floor, phone screens and the board over the door |
| `Tools/Blender/train_set.py -- <root>` | `Train.fbx`: the carriage and the London outside it |
| `Tools/Blender/train_gareth.py -- <root>` | `GarethTrain.fbx`: Gareth in his suit, rigged, acting the call |
| `Tools/Blender/render_train.py -- <root> <gareth.blend> <train.blend> <out>` | stills of each intro shot |
| `Tools/Audio/office_scene.py <root>` | the office scene's voices, room sound and `OfficeScene.json` |
| `Tools/Textures/office_textures.py <root>` | wood, parquet, rug and painting |
| `Tools/Blender/office_set.py -- <root>` | `Office.fbx`: Josiah's office |
| `Tools/Blender/office_cast.py -- <root> <Josiah or Peter>` | `Josiah.fbx`, `Peter.fbx`: rigged with Gareth's code, acting the scene |
| `Tools/Blender/render_office.py -- <root> <josiah.blend> <peter.blend> <office.blend> <out>` | stills of each office shot |
| `Tools/Blender/codex_portraits.py -- <root> <name> <blend>` | the codex portraits |
| `Tools/Blender/render_shots.py -- <root> <lundown.blend> <out>` | the screenshots above |

Run them with `blender -b -P <script> -- <args>`, except those in `Tools/London`, which are plain Python: run `london_plan.py` and then
`london_build.py`, about a minute each. If you change Westminster, run its two scripts first.

## Known gaps
- The city beyond Westminster has been compiled, and its files, routes and lanes checked, outside Unity. It has not been run in it yet, so
  the frame rate hasn't been measured.
- The new streets have no name plates on their walls; the names come up under the radar and on the cards. The shops there are made up.
- Cars don't turn into streets with no way out. Some are parked there, and now and then one drives out.
- The new districts have no reflection probes, so wet roads there reflect the sky but not the buildings.
- Where a building's height isn't mapped it is estimated. Facades suit the building's type; only the landmarks above follow the real fronts.
- Statues stand in the right places under the right names, but the figures are generic.
- The land is flat, and the Underground and most shop names are left out.
- The Citizens and the save system have been compiled and the crowd simulated outside Unity, but not yet played in it.
- Passers-by use the Citizens' three models, so there are only men for now. Untick `Passers By` on the `People` object to do
  without them. `Lundoner.prefab`, the old one made from Big G, is no longer used.
- Citizens talk in text only. They walk the pavements and cross where paths meet, without waiting for the lights.
- There are no missions or wanted levels yet.

## Credits
Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, available under the Open Database
License (ODbL). `westminster_data.json`, `Westminster.json`, `Map_Westminster.png`, `Tools/London/london_data.json.gz`, and everything in
`Resources/London` and `Environment/London` are derived from it, so anything
you publish with them must keep this credit. Street lines contain OS data © Crown copyright and database right.
The full map in the game shows the credit too. The part outside Westminster was read from the
[Overture Maps Foundation](https://overturemaps.org)'s release 2026-12-16.0, keeping only what comes from OpenStreetMap.

The stand-in voices in the story scenes are computer-generated with [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0).
