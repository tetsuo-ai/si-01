# A whole film

Make a film in our order of work: lock the story, the look and the stills before the takes, test small, and pass the final checks.

## The short version

- Work in one order: story or song, look, stills, takes, cut, post, delivery.
- Lock each stage before the next one starts. A lock is a stage that is approved and frozen.
- Words and stills are quick to change, and takes are slow. Lock the quick stages before you make many takes.
- Keep one folder for the film and one notes file with the state at the top.
- Keep every description in one file and build every prompt from it.
- Test with a few stills or takes before any batch.
- Review each cut with shot numbers burned in, and fix only what was flagged.
- The finished file passes checks on frame 0, the song, sync and format.

## How the work runs

| Stage | What you make | What is locked when it is approved |
|---|---|---|
| Story or song | The story on one page: named people, what one of them wants, who or what is in the way, a turn, a cost. For a music video, the song and a map of it: tempo, beats, the time of each sung word, the drops. | Story lock. A change to the song after this sends every sung shot back, as it did on CAN MACHINES THINK. |
| Look | Frame 0 and two or three key frames, made from her sheet. | Look lock: the look block and the frames that show it. |
| Stills | A sheet for each person, object and place. Then the board: one still for each shot. | Each still, one by one. |
| Takes | One take or more for each shot, by kind of shot. | The pick for each shot. |
| Cut | The picks laid on the song, in a review copy with shot numbers. | Cut lock. |
| Post | Graphics and lyric type drawn over the locked cut. | The finished picture. |
| Delivery | The final file, checked. | The file. After this, only a flagged fix. |

The manual has a page for each making stage: [The song](song.md), [Your first still](first-still.md), [Your first moving shot](first-shot.md) and [A singing shot](singing-shot.md).

[hello, world](https://si01.agenc.ag/films/hello-world/) shows the first three stages in three prompts. The song was made in Suno. This was its style prompt:

```prompt
Melodic drum and bass anthem, 160 BPM, A-flat minor, emotional female vocal, storytelling verses over half-time drums, explosive euphoric chorus drops, chopped vocal hook in the drop, rolling breakbeats, deep sub bass, soaring synth leads, cinematic strings, big risers, cyberpunk synths, hopeful and uplifting, wide festival mix
```

This look block was in every still prompt of the film:

```prompt
Art style: premium 2.5D anime cinematic, matching the reference images exactly: anime faces and proportions rendered with soft painterly three-dimensional shading and glossy realistic materials, like a high-end anime game cinematic trailer. Cinematic lighting, atmospheric haze, depth of field, subtle film grain, rich fine detail, crisp focus on the subject. Never flat cel shading, never photorealistic, never cartoonish. Every person in the image is drawn in this same style.
```

Its first sheet of her was asked for like this, with her ID block after it. That sheet was later replaced, because it put the sword in all three views: do not copy the sword line into a sheet unless she carries the sword in every shot.

```prompt
Character reference sheet on a plain mid-grey studio background, 16:9 landscape. Four views of the SAME woman side by side, same exact outfit in every view, neutral standing pose, arms relaxed: (1) front full body, (2) three-quarter full body, (3) back full body, (4) a large head-and-shoulders close-up of her face. Her sheathed katana hangs at her left hip in the three full-body views. Even soft studio light, no shadows on the background.
```

Its replacement has no sword and upright flag patches, for the reasons in [Your first still](first-still.md).

## Why the quick stages are locked first

A story changes with a sentence and a still with one prompt. A take is slower to make, and a late change to the story discards every take made for it. Each of these happened on a film:

- [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/) was finished once, and its story after 0:44 was then replaced. The second story was approved as a board of 51 stills before any take was made, and the cap rule, the offered crown and the shape of the rocket were all settled there.
- [ZERO, ONE](https://si01.agenc.ag/films/zero-one/) had four critics read its treatment while its first sheets were being drawn. The rewrite replaced most of it.
- [ADA LOVE](https://si01.agenc.ag/films/ada-love/) first had a board of 104 stills cut on the beat. It read as a montage. The film was rebuilt around an agreed arc. The first verse and the first chorus were each approved before the next was started, and the other 53 shots then went out in one pass.
- hello, world had 36 of 101 stills flagged in one review and made 45 of them again. Later it previewed 32 replacement stills as held frames on the song before it made takes from them.
- [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/) had its song remade after the first cut was done, with every line moved. The cut was kept as data, so the board, the picks and the takes were mapped onto the new timing, and the 23 sung shots were taken again on the new vocal.

## The project folder

One folder holds the film. This is how hello, world kept its own:

```text
hello-world/
  NOTES.md    the state at the top, the log below
  audio/      the song, its stems and the song map
  cast/       her sheet and the general's
  ref/        the style frame and the first references
  prompts/    one text file for each still, as sent
  stills/     every still, every version kept
  shots/      the prompt and the takes for every shot
  edit/       the cut list
  render/     the renders
  review/     the checks on each render
```

[The kit](https://si01.agenc.ag/kit/) makes and keeps a folder like this for you with `si01.py start`: `film.json`, `notes.md`, `song/`, `orders/`, `drop/`, `sheets/`, `stills/`, `takes/`, `voice/`, `sfx/`, `set-aside/`, `cut/` and `out/`, with `story.md` beside them once the story is written.

Keep the prompt beside the thing it made. Our later films write a small file next to every still and take with the model, the prompt, the references, the size and the seed. Keep rejected stills in a folder of their own, and publish nothing from it.

## The notes file

The top of the notes file is a short state block: what is approved, what is next, and the newest file to look at. The log runs below it with dates: each decision, each thing set aside and the reason. A new session starts by reading it.

The descriptions live in one other file. hello, world kept its shots, references, timing and prompt blocks in one source and generated everything else from it. ZERO, ONE kept every description of every person, object and place in one file, so no two shots could disagree.

## Small tests before batches

- A first run is small: at most six stills or four takes. An approved batch then goes out all at once.
- Test each kind of shot once before its batch. ZERO, ONE ran three motion tests before its 92 takes. NOT ABOVE YOU ran a lip sync pilot, and later made 58 takes at once.
- A new look gets one short test in motion before the film is made in it.
- Draft takes at 480p and finish the accepted ones.

## What a finished file must pass

- **Frame 0.** It is the thumbnail: complete, at full opacity, with no fade in. Pull the first frame out of the file and look at it alone. Frame 0 of ZERO, ONE shows the rule of its story.
- **Format.** 1920x1080, H.264 video with AAC LC audio, the index at the front of the file so it starts playing at once, colour tagged and converted as BT.709. ffmpeg converts with BT.601 by default even when the file is tagged BT.709, which CAN MACHINES THINK found as a warm shift. Set the matrix on both sides.
- **The song.** Its timing is the file you started with. The final of hello, world measured 0.01 ms and 0.015 dB from its master.
- **Sync.** Each sung shot sits at zero or one frame of lag in the final, the same as in its take. Check it the way [A singing shot](singing-shot.md) does, on the finished file.
- **The words.** If the film draws its lyric, every sung word is on screen: 481 checked in hello, world, 238 of 238 in NOT ABOVE YOU, 584 of 584 in ZERO, ONE.
- **Motion.** Watch the whole film play. No take stutters on held frames, no cut hides inside a take, and no stretch sits dead without a reason.
- **Her.** [Regulation](../character.md) holds in every shot.

After delivery, a fix replaces only the flagged frames. ZERO, ONE spliced four ranges into its delivered file and proved that every frame outside them was identical and the audio unchanged.
