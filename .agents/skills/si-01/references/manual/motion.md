# Writing prompts for moving shots

Write a shot script a video model can follow, keep SI-01 on model through the take, and tell from the frames when a take has failed.

## The short version

- Every shot moves for a reason or holds for a reason. Write the reason first.
- One camera per shot: one move, with a distance, a time and an end.
- Script the take by the second. Every person in frame gets a line in every beat, and so do her hands.
- Paste her lock lines into every take: cap on, eyes that never glow, chrome forearms, one of her.
- Camera moves go to Seedance 2.5. A face that sings goes to MiniMax H3 with the real vocal, and a quiet hold can go to either, as in [A singing shot](singing-shot.md).
- One continuous shot is one generation.
- Events arrive late, a reference image does not pin frame 0, and the first frames spring. Check every take.

## A move for a reason or a hold for a reason

Plan the motion on [the board](board.md), before any take. Each shot gets a move, a trigger and a reason. A trigger is something in the song or the frame: a drop, a word, an action that finishes. A hold is a decision too, and its reason is written down.

We wrote the first such plan for [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/), after two test takes that each held and then rushed forward and read as the same zoom. The plan had sixteen moves of fifteen kinds and held five shots on purpose, plus every sung shot. Its rules:

- No two neighbouring shots use the same kind of move.
- The big moves land on the drops and grow toward the last one.
- Holds and quiet moves are at least a quarter of the shots.

Two Seedance 2.5 takes from that plan peaked at 14 to 17 pixels of camera motion a frame, and one later dive at 69. The MiniMax H3 takes they replaced sat at 0.4 and 1.8.

A hold still needs a script. This one plays at 1:28: her hands stay folded while the girl works, and the quiet carries the scene.

```prompt
Close on the kitchen table. 0.0-3.7 s: the girl's small hands press the balsa fin onto the rocket body and hold it while the glue sets; at 2.0 s she lets go carefully and the fin stays; beside her the chrome hands stay folded on the table, still, never reaching in. The camera is locked off. Premium 2.5D anime cinematic footage continuing exactly from the first frame: the same drawn painterly anime style, the same characters, faces, hair, clothes, place and light; it stays drawn anime, never photoreal. SI-01 is the woman in the navy officer's uniform with gold buttons, the crimson-lined coat-tail, chrome forearms and hands and chrome legs, a glossy black bob with blunt bangs and crimson eyes, and her navy peaked cap with the gold eagle badge, which stays on her head the whole time; her face, hair, cap and uniform stay exactly as in the first frame. Her irises are a deep crimson, natural and matte like the first frame; no light ever comes from her eyes; the whites of her eyes stay white. The girl keeps her face, her light-brown ponytail and the small white bunny clip in her hair exactly as in the first frame. Nobody cries and nobody has tears. Nobody cheers, waves, claps, jumps or smiles at the camera; every reaction is small and quiet. Only what is described moves; no new people appear; nothing passes through anything; natural anatomy. One continuous shot, no cuts, no new camera angle. No text, letters or logos appear.
```

MiniMax H3 at 2K from the board still, 4 seconds. It is shown without the count of fingers it ran with. The girl's action has a time on it. SI-01's line says what her hands never do.

## One camera per shot

Give the camera one move and write it as a measurement: how far, over how long, where it ends. Ours read `about one metre over 4 seconds` and `about 30 degrees over 5 seconds`.

For a move that starts on a hit, attach the song as a timing reference and put the trigger on a whole second. On the first drop of NOT ABOVE YOU the song slice starts 2 seconds before the cut, so the drop falls at the 2-second mark. The camera lines of that prompt:

```prompt
0-2 s: the camera holds at shoulder height. At the 2-second mark, on the drop in @Audio1, the camera rises straight up between the two walls of towers at a steady elevator pace, about 40 meters in 3 seconds, its view staying level the whole way, and the crowd drops away below the bottom of the frame. 5-6 s: the rise slows to a dead stop level with the giant face near the top of the central tower.
```

Seedance 2.5 in reference mode at 1080p, 6 seconds.

- A strong move needs a start framing and an end framing. From a frontal still, reference mode turned a 90-degree arc into a gentle push. The takes that moved hard started somewhere visibly different from their still.
- Write the move and the height, never the machine that would carry the camera. A device named in a camera line can be drawn into the shot.
- Describe the camera and leave the light alone unless the shot needs it. In [ADA LOVE](https://si01.agenc.ag/films/ada-love/), `wave of light` and `core brightens` added streaks and blooms.

## A script by the second

A take prompt has four parts: what the first frame shows, the action in second ranges, the camera, and what must stay the same. The action part follows these rules.

- One action and one camera move per shot, with the key motion inside the first 2 seconds.
- Every person in frame has a line in every range, the ones who only watch included. What the script leaves out, the model improvises.
- Say where each hand is and what it holds: `Her chrome hands stay resting on the rail.`
- Say what does not move: `The crowd stays still.`

## What we measured in our takes

### Events arrive late

In [ZERO, ONE](https://si01.agenc.ag/films/zero-one/) four prompts put a time on a story event. The takes did all four, late.

| The prompt asked for | It happened at |
|---|---|
| the guard drops at 0.6 s | 2.25 s |
| the ring turns white at 2 s | 2.9 s |
| the flame lights 0.8 s after the press | 2.8 s |
| the ring goes dark at 0.4 s | 1.5 s |

The shots were 0.75 to 2.6 seconds long, so each event would have fallen after its cut. Find the event's frame and set the in-point from it, as [the cut](cut.md) describes. A draft's 1080p finish kept the draft's event frames exactly on the four takes we compared, so measure on the 480p draft.

### A reference image does not pin frame 0

In Seedance 2.5 reference mode the first image guides the take without fixing its first frame. In ADA LOVE a waist-up first frame came back full length, from farther away. When a take must open on an approved still, use first-frame mode.

With a first and a last frame, whatever differs between them dissolves in. An empty stair and a full one made a crowd fade into view in NOT ABOVE YOU. Make the two frames agree, or drop the last.

### The first frames spring

A Seedance 2.5 first-frame take opens on the still, then zooms in by about 0.7 % over frames 0 to 3. We measured it in [WILL I BE OKAY](https://si01.agenc.ag/films/will-i-be-okay/), where every cut jolted. Enter the take a few frames in: [THE FIRST LIGHT EVER SPOKEN](https://si01.agenc.ag/films/first-light/) entered every draft three frames in.

### What triggers an unwanted cut

- **A camera line that names a tighter subject than the first frame.** `the camera holds on her face`, over a medium-shot still, gave a cut to a close-up at 0.3 seconds. ZERO, ONE and [THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/) say `holds still on the framing of the first frame`.
- **A whip pan.** We ask for about one second of pan, then a hold. The whip in NOT ABOVE YOU ran 0.83 seconds and did not cut.
- **Several shots in one generation.** WILL I BE OKAY ran five shots as one 9-second take. The first ran 2.8 to 3 seconds against a planned 1.79, and later ones 1.4. Place each by its measured cut.
- **Nothing at all.** A take in THE FIRST LIGHT EVER SPOKEN cut 10.8 % closer at frame 10, unasked. The shot now starts at frame 10.

Our camera lines end with `One continuous take; the camera does not cut.`

### Held frames

A take can hold frames. One in NOT ABOVE YOU carried 12 frames of motion a second in a 24 fps file. ZERO, ONE asked for `no held frames, no stepping` and still had takes with one frame in four held. Step through hands and mouths: two matching neighbours are a hold. We re-roll those takes.

## The lines that keep her on model

The still carries her look into frame 0. After that the words hold her. Take them from [what is the same in every frame](../character.md) and [what breaks her](../character.md).

- **Eyes.** In [WANTED](https://si01.agenc.ag/films/wanted/), Seedance 2.5 first-frame takes turned her red irises into glowing eyes unless the prompt said they were natural eyes that never glow. Check every take of her face.
- **Cap, chrome and count.** The cap stays on her head the whole time, her forearms and hands stay chrome, and there is only one of her.
- **The sword.** One katana, sheathed at her left hip, never changing side.
- **Her whole figure.** On a long move in ADA LOVE, Seedance 2.5 drew her full-length body with odd proportions. On a long move in a Seedance take we frame her from behind or from the waist up.

This prompt opens THE FIRST LIGHT EVER SPOKEN. Its last part is her lock.

```prompt
SCENE CONTEXT
The first frame is the shot. Hook frame. Medium-wide shot at eye level on the narrow steel catwalk that rings the rim of the old white radio dish at night: SI-01 stands alone at the railing, three-quarter to the camera, her face turned to look straight into the lens, her chrome hands resting on the rail. Behind and above her the Milky Way arcs across the whole sky in a dense river of stars; below her the great white bowl of the dish curves away, pale in the starlight; far below, the small control cabin's one warm window. Cool blue-white starlight rims her cap and shoulders; the warm window light catches the gold eagle. She is calm and still, mouth closed.

ACTION
0-2s: SI-01 stands at the railing looking straight into the lens, calm; a faint breeze stirs the hem of her coat and the ends of her black bob. 2-4s: she blinks once and keeps looking into the lens; the cabin window far below glows steady.

CAMERA
The camera pushes in about one metre over 4 seconds, from the medium-wide shot toward her face; the stars behind her stay still. One continuous take; the camera does not cut.

POSITIVE LOCKS
The whole clip stays in the locked clean anime look of the first frame, from the first frame to the last: clean, precise, unbroken dark line art on every character and object; flat two-tone cel shading with hard-edged shadow shapes on skin, hair and cloth; chrome drawn as crisp bands of white highlight and dark reflected shapes; painted skies and soft glow halos only around light sources; a warm rim light from warm sources and a cool one from the moon and holograms; rich saturated colour with deep navy shadows. Lines and shadow shapes stay crisp and stable from frame to frame and never boil, smear or melt. Not photoreal. Not 3D CG. Not glossy 2.5D anime. Not watercolour. No grain. Real-time speed, no slow motion.
SI-01 (navy officer's uniform with stars-and-stripes shoulder boards, black bob with blunt bangs, a light dusting of freckles): her navy officer's peaked cap stays on her head the whole time; her crimson eyes are normal human eyes, never glowing; her forearms and hands stay polished chrome; exactly two arms and two hands. There is only ONE SI-01.
SI-01's ONE red-hilted katana stays sheathed at her LEFT hip in one straight black scabbard; it never changes side. Her chrome hands stay resting on the rail.
The world stays exactly as in the first frame: nothing new enters the frame; no rain, no stairs, no drones, aircraft or camera equipment anywhere in the picture.

SOUND: none needed; the film's music plays over this clip. No subtitles, no on-screen text.
```

Seedance 2.5 Draft at 480p from the still, 4 seconds, finished at 1080p from the same draft.

## Physics in words

A video model copies the state of the first frame and the literal words of the prompt. It does not work out cause and effect, so the prompt has to.

- Write the cause and its result in one beat. The landing take in ZERO, ONE says `because of the landing the front fork and the rear suspension dive deep`, then caps the event: `One landing only, both tyres together: no bounce back into the air`.
- Thrust points away from travel. The turbine motorcycle in that take drives on with `its long white-blue flame pointing straight back`.
- Make the first frame agree with the motion. Side-on riding stills in ZERO, ONE had a road that bent away into depth, and the motorcycle animated as a sideways slide. Four shots were redrawn with the road parallel to the motorcycle and taken again.

## One continuous shot is one generation

In ADA LOVE a move through a window toward her singing face was first built as three legs joined at shared frames. It read as three shots, and the join at 146.12 seconds measured a 1.4x frame change. A single take that ended on her singing face came next, and its lips did not follow the vocal. The film drops the window. In its place is a different shot, the archive aisle, made as one Seedance 2.5 reference take, with the key pictures attached in order of appearance and the song as timing. She is seen from behind, so there are no lips to sync, and the next cut goes to her MiniMax H3 close-up.

Its prompt, as it ran, is on the [ADA LOVE prompts page](https://si01.agenc.ag/films/ada-love/prompts/#ada-love.c2-05.v). It gives the first frame, the place, one camera that travels with her at shoulder height, the action by the second on the beats of the song, and what stays locked: she is seen from behind the whole time, there is only one of her, and her cap stays on.

Seedance 2.5 in reference mode, 8 seconds, three images and the song. It plays from 2:22 to 2:30.

## Check every take

Watch each take at full speed, then step through it frame by frame. [Your first moving shot](first-shot.md) has the full list. Three checks come from this page:

1. How many frames it sits on its still before it moves.
2. Any cut nobody asked for.
3. The frame on which the story event happens.
