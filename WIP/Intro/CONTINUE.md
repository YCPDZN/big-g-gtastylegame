# Train intro: where it was left (22 December 2026)

Keyword: **CHARING CROSS**

Nothing here is used by the game yet. It sits outside `Assets`, so Unity ignores it.

## What was asked for
The game's opening, set in 2026 (the present day). Big G (Gareth Williams) is sitting on a train, on the phone to
Josiah Richards. Josiah tells him there's a conspiracy against the Prime Minister. As civil servants they must not get
involved directly. The Prime Minister is never named.

## Done
- `voices/`: the 15 lines, AI voices (Kokoro, `bm_george` for Gareth, `bm_lewis` for Josiah), 24 kHz, no phone effect yet.
  `lines.json` has the speaker, words and length of each.
- `model/GarethSuit.fbx`: the suited Gareth the user attached (`gareth_williams2.glb`, 161 MB, too big for GitHub), cut
  from about 5 million triangles to 62k and re-baked to 2048 maps. 1.83 m tall, faces -Y in Blender. **No skeleton yet.**
  This is the model for the intro. The one in `Assets` wears a black vest and jeans.
- `tools/`: the scripts that made them. Their paths point at the temporary workspace they ran in. `bake.py` reads the
  first part of `s.py` and needs the original GLB.

## Script
| | | |
|---|---|---|
| 1 | Gareth | Josiah. I'm on the train. |
| 2 | Josiah | Good. Anyone sitting near you? |
| 3 | Gareth | No. Carriage is empty. What's wrong? |
| 4 | Josiah | There's a conspiracy, Gareth. Against the Prime Minister. |
| 5 | Gareth | You mean a leadership challenge. |
| 6 | Josiah | No. I mean a conspiracy. Names. Dates. Money. People inside the building. |
| 7 | Gareth | Then we take it upstairs. |
| 8 | Josiah | Upstairs might be in on it. |
| 9 | Josiah | Listen to me. We're civil servants. We don't pick sides, and we do not get involved. Not directly. |
| 10 | Gareth | Not directly. |
| 11 | Josiah | No emails. No statements. Nothing with our names on it. |
| 12 | Gareth | So what do we do? |
| 13 | Josiah | We watch. We listen. And we make sure the right people find out. |
| 14 | Josiah | Get off at Charing Cross, and walk. And Gareth? Don't use your work phone again. |
| 15 | Gareth | Josiah. This is my work phone. |

## Still to do
1. **Rig him.** Same 22 bone names as `BigG.fbx`, joints moved to fit the suit, then skin weights. The pose helpers in
   `Tools/Blender/bigg_moves.py` (two-bone IK) can be reused.
2. **Animate the call.** Seated by the window: phone buzzes in his hand, he looks at it, lifts it to his right ear, listens
   and talks, lowers it when the line goes dead. A small mouth movement driven by his voice.
3. **Build the carriage** in Blender (seats, table, windows, lights) and scenery that slides past, using the game's own
   facade materials.
4. **Sound.** Phone filter on Josiah, train rumble, phone buzz, line going dead.
5. **Unity.** An intro scene built by a new part of `MenuSceneBuilder`, camera shots, subtitles, a "22 December 2026"
   caption, a skip button, then load Westminster. `MainMenuController` should send New Game there first and fall back to
   Westminster if the scene is missing. Add it to `ListScenes`.
6. **Check** that it compiles against Unity 6000.6.7f1, and look at stills of each shot.

## To ask the user
Should Gareth stay in the suit once the game starts, or change to the vest and jeans?
