# A singing shot

Put her mouth on the real vocal: slice the stem, make a first frame fit for singing, pick the model, and accept or reject the take.

## The short version

- Split the vocal from the song. The stem is for the model. The film plays the song file you started with.
- Cut a slice of the vocal that starts at the shot's start, 0.1 to 0.3 seconds before the first sung word.
- Make the first frame for singing: her face large and toward the camera, mouth and eyes clear, lips closed or just parted.
- Send the still and the slice to MiniMax H3: reference mode when she or the camera moves, Lip Sync when one still holds for the line.
- Keep mouths away from a model that writes its own sound. In our takes Seedance 2.5 often sang the line again in its own timing.
- Accept a take on two checks: its sound is your vocal with no lag, and her mouth opens on the words and rests in the gaps.

## Split the vocal from the song

We split songs with Demucs, as [The song](song.md) describes. Listen to the vocal stem by itself. The model moves her mouth on every echo in it. In [THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/) a repeated echo made a take look dazed until the echo was muted in the slice.

The song's timing never changes: nothing is stretched, re-pitched or cut. The take's own sound is dropped in the cut.

## The slice that starts at the shot's start

- Start the slice where the shot starts in the song. The [ADA LOVE](https://si01.agenc.ag/films/ada-love/) shot below enters the film at 164.44 seconds of the song. Its slice starts at 164.19 and runs 5 seconds.
- Start in the breath, never in silence. Three chorus takes in THE GOOD EARTH had slices that began on a muted stretch, and the first 0.7 seconds of each could not be used.
- Our reference takes run up to 15 seconds. THE GOOD EARTH held sync across two lines in takes of 11 to 13 seconds. Lip Sync needs at least 5 seconds of audio.
- Write the slice start down with the take. In the cut, the take enters at the shot's start minus the slice start, plus any lag you measure.

## The first frame for singing

[hello, world](https://si01.agenc.ag/films/hello-world/) put this paragraph in the still prompt of its sung frames. This is still h16, with its own expression line.

```prompt
SINGING FRAME: this image is the first frame of a lip-synced singing shot. Her face is large and sharp (chest-up or closer, eyes-to-chin about 18 percent of the frame height unless the scene says otherwise), turned toward the camera (front or a slight three-quarter angle, never profile) with her eyes on the lens; her mouth, chin and eyes are completely clear (no hand, hair strand, wire, object or hard shadow across them); her lips are just parted or gently closed, a breath before she sings. Her expression and head angle follow the EXPRESSION line exactly; no stiff symmetrical passport-photo pose, no chin-down look from under the visor, no smirk, no narrowed or heavy-lidded eyes unless the EXPRESSION says so. EXPRESSION: steady and solemn: eyes level on the lens, slight three-quarter angle, lips gently closed.
```

- Each sung frame gets its own placement, camera height and expression. One shared paragraph gave hello, world the same centred, chin-down frame every time.
- Her face is large. One medium shot in ADA LOVE would not sync because her mouth was small in the frame.
- Leave room for the camera. A rising take in THE GOOD EARTH began lower than its still and cut off her cap.

## The model that follows a vocal, and the kind that re-times it

| Model and mode | What it takes | What it did in our takes |
|---|---|---|
| MiniMax H3, reference mode | The still, the slice, a prompt | Copied the slice into the take and locked her mouth to it. Did not pin frame 0. |
| MiniMax H3 Max Lip Sync | One still and the audio, no prompt | Animated the still for the length of the audio, with no camera move. ADA LOVE made its singing close-ups this way. |
| Seedance 2.5 with reference audio | The still, the slice, a prompt | Often wrote its own sound. In [WANTED](https://si01.agenc.ag/films/wanted/) five of five of her sung takes did not carry our vocal. With a prompt that orders the audio copied and locks every other figure, it held in three sung shots of [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/). |

This prompt ran on MiniMax H3 at 2K in reference mode. It made the take of her stepping into the woven study at 2:44 of ADA LOVE.

```prompt
subject_definitions:
<Subject 1> is SI-01, the young woman in Image 1: a navy officer's peaked cap with a glossy black visor and a gold eagle badge, a sharp short black bob with straight bangs, natural red eyes, pale skin, a navy double-breasted uniform with gold buttons and stars-and-stripes shoulder patches, chrome forearms, a long navy coat-tail lined in crimson.
Audio 1 is the singing voice of <Subject 1>, a young woman singing in English, clear and full of feeling, reused as the complete audio track of the target video.

summary:
[reference generation + audio reuse] The target video is one continuous 2.5D anime shot that starts exactly on Image 1: the same framing, the same people in the same places, the same room and light. Audio 1 is reused in full as the soundtrack and <Subject 1> sings it, her lips, jaw and breathing locked to every syllable of Audio 1. Nobody else sings.

retention_analysis:
Image 1: fully_preserved - every person, their faces, clothes and positions, the props, the room and the light exactly as in Image 1.
<Subject 1> (appears in [Shot 1]): fully_preserved - her face exactly as in Image 1. There is only one of her.
Audio 1: fully_copy - Audio 1 is reused 1:1 as the target video's complete final audio track.

detailed_description:
Premium 2.5D anime cinematic, exactly the style of Image 1: the room around her stays a living Jacquard tapestry woven of silk and gold threads in warm candle amber, and SI-01 stays solid and real. Her red eyes stay natural and never glow; her cap stays on her head; her face stays exactly as in Image 1; her hands stay below the bottom edge of the frame.
[Shot 1] SI-01 steps slowly forward through the doorway into the woven study, singing softly with wonder, the woven threads of the doorway parting around her like a silk curtain, warm candlelight on her face. The camera pushes slowly in to a close-up of her face. Whenever Audio 1 carries her voice, <Subject 1> (S1) sings it, the mouth shaping every word exactly as it is heard; while Audio 1 is silent her lips stay closed. Everyone else keeps their mouths closed.

overall_soundscape:
The copied audio of Audio 1 is the only sound; nothing is added.

non_diegetic_music:
No music.
```

The last sentence of the shot names everyone who must stay silent. It does not always hold: in [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/) a second figure sang along in one take with that sentence in the prompt. Check every face in a sung take.

## How we accept or reject a take

1. **The sound.** Reference mode puts the slice into the take's own soundtrack. Lay that soundtrack against the slice: the same waveform, with no offset, for the whole sung part. [The kit's](https://si01.agenc.ag/kit/) `si01.py check` on the take reports the lag against the slice, in milliseconds and frames, and how closely the two match. Measured as the share of sung time that holds, the first four sung takes of CAN MACHINES THINK held 97 to 100 percent. A take that carries some other sound is rejected: two retakes in [ZERO, ONE](https://si01.agenc.ag/films/zero-one/) came back that way, and the earlier take stayed.
2. **The mouth, by eye.** Mark eight to ten moments on the vocal as sung, soft or silent, and crop her face at each. Her mouth is open on sung words and closed in silence. For a Lip Sync take this is the only check, because its sound is the audio you sent. In ADA LOVE one such take passed on sound while her mouth stopped before the line did.
3. **The lag of the mouth.** A take passes at zero or one frame. Step through the first sung word: her lips should part on the frame where the waveform of the vocal rises, or one frame after. `si01.py check` also draws a mouth strip, the take at the start of every sung word in the shot, one tile each, and says on which frame of the take the shot starts. Its take strip shows the whole take, from the first frame to the last.

The checks in [Your first moving shot](first-shot.md) apply as well.

## When sync drifts

| What you see | What we did |
|---|---|
| Her mouth starts late. | The slice began on a muted stretch. We cut in after it, 0.1 to 0.3 seconds before the first sung word. |
| One small offset through the whole take. | We slid the take in the cut by the measured lag. |
| Her mouth closes inside a soft held note, on Lip Sync. | We sent a compressed copy of the slice: a noise gate, 8 to 1 compression, a limiter. On a wordless part that copy made her jaw chew sideways, and the plain slice went back in. |
| Her mouth barely moves in a medium shot. | We moved closer. ADA LOVE merged three shots into one walking take in reference mode. |
| Her mouth opens late on a long held note, on MiniMax H3. | [THE FIRST LIGHT EVER SPOKEN](https://si01.agenc.ag/films/first-light/) made that one shot on Seedance 2.5 with a timed line for each held word, and it synced. We send a sung shot to Seedance only after MiniMax H3 has missed it: three shots in CAN MACHINES THINK and this one. |

A retake can be worse than the take it replaces. Measure each one and keep the better.
