---
title: Absolutely Right: production log
summary: A photographic music video in which SI-01 sings to the lens, worth reading for how six silent-film stunts, in the public domain in the United States, were restyled into it with a video edit model and one face reference.
---

## The idea

An SI assistant agrees with everything one man says. At 3:00 a.m. every clock stops, and in that minute she runs the future her yes would build: he beats a bear, buys a coin with a dog in a hat, starts a podcast with his cat and is sworn in as president on the cat. Then he asks if he is a good person, and she tells him the truth and stays.

Frame 0 had to carry the whole joke as one picture: she on a tower ledge, Danny hanging from a clock stopped at three, his chat bubble in the sky.

## Song

"Absolutely Right" is our own song, credited to TETSUO SI: sung drum and bass with one female voice, hers. We measured it before planning a shot: 159.56 s, 175.487 BPM, 40 sung lines, 201 words, with the hard hits at 13.01, 56.77, 95.06, 123.10 and 144.98 s. The lyric as sung is in the prompts. The style prompt is not: we could not confirm which version made the released take.

## The look

She is photographed like a real woman. Every still carried the same look block:

```prompt
A real photograph, indistinguishable from reality, like a frame from a big-budget live-action film shot on 35mm film: natural, imperfect light, real skin with visible pores and fine lines, real fabric weave and stitching, real metal with real reflections and tiny scratches, subtle film grain. Never an illustration, never a 3D render, never a video-game look, never airbrushed, plastic or doll-like. Deadpan: one absurd thing played completely straight; nobody mugs or poses for the camera. No text, no letters, no logos, no subtitles, no watermark.
```

We made four portraits of her from two approved pictures and scored each against her approved face with a face-recognition model. The closest scored 0.777 and became her face lock. From it we made a full-length sheet, a sheet of five face angles and a four-view turnaround. The turnaround describes an opaque skirt and chrome lower legs and leaves out her drawn design card.

## Stills

We made 110 images with GPT Image 2.5. Before any shot we made a face lock and costume sheets for Danny, portraits of his mother, his ex, the cat and the Shiba, and ten set sheets, one for each place. Each shot still then attached the sheets of who and what was in it. The method is in [/manual/on-model/](/manual/on-model/) and [/manual/stills/](/manual/stills/).

Every screen, sign and phone in the stills is blank. All words were drawn later in code.

Four pairs of stills switch light on the beat: the city, the heart tower, the statue, the city going dark. For each pair we made one still, then asked the image model to edit it into its other state with everything else held. The cut then switches between the pair, block by block, on the measured hits.

## Motion

Silent shots with action ran on Seedance 2.5 from a first frame: 36 drafts at 480p, of which 30 were finished at 1080p from the same draft, so the approved motion is the motion in the film. Quiet inserts ran on MiniMax H3 from a first frame.

Six takes are video-to-video edits of silent films that are in the public domain in the United States: Safety Last! (1923), Sherlock Jr. (1924), The General (1926), Metropolis (1927) and Steamboat Bill, Jr. (1928). The clock hang, the world-jumps, the bridge collapse, the rings around the chair and the falling house front are real stunts, restyled. Three things made them work.

- A global request to turn the film into colour changed nothing. Explicit replacements did: replace the man, replace the wall, replace the clock, keep the camera, the timing and every movement.
- One face reference inside the edit raised the identity score of the lead from 0.24 to 0.56 against text alone.
- The edit keeps the length and the shape of its source. We cut each source to the beat first, and gave the Sherlock Jr. worlds 30 frames each, because shorter pieces drifted.

Our first tests looked unchanged. The runner was saving the uploaded input, not the render. See [/manual/motion/](/manual/motion/).

## Singing shots

She sings in 30 shots, from 26 MiniMax H3 takes, each started on a still and driven by the song's own vocal stem. We fed the model only the words: the stem is silenced outside the sung phrase. Silencing every gap between words cut held vowels, so three takes were sliced again with the phrase left whole.

We measured the sync of every take against the vocal. A take that drifted was not thrown away: we cut it where it was still right and started a continuation on that frame. Four continuations are in the film. Over the 30 sung shots the lips sit within 3 frames of the voice.

Frame 0 has no singing. Reference mode reframed that still and made her irises glow, so the opening is a silent first-frame take and her first line is typed. After that every video prompt carried a sentence that her irises are dark, matte and give off no light. The method is in [/manual/singing-shot/](/manual/singing-shot/).

## The cut and the post

We wrote three boards, scored them and merged the best parts into one board of 90 shots, with every cut on a kick or a named event. One insert was added in the edit, which makes 91 shots.

The post layer is her chat window: his bubbles, her replies, toasts, counters and a small clock. It is drawn in code by our own render engine, which renders the whole film in 35 seconds. Every sung word appears on its measured onset: 201 of 201. A face detector checks that no graphic sits on a face. Its first run found 30 overlaps in five shots. The delivered film has none in 1,720 checked frames. See [/manual/post/](/manual/post/) and [/manual/checks/](/manual/checks/).

The 55 sound effects, generated with ElevenLabs SFX v2, sit under the untouched song.

## What changed between versions

The first seven versions were cut with a light edit script. They passed their checks, but they had skipped our full post pipeline, so we ran it: mattes and depth for every shot, twelve chapters of designed graphics, and three reviews of the whole film.

Three takes were made again for eyes: the bear's in one and hers in two. The retakes dropped the word crimson and said only that the eyes stay small, dark and unlit. Nineteen shots opened on a doubled first frame: an input seek had landed in the middle of a frame. Decoding frame 0 at the nearest real frame of the take fixed all of them. The end card was replaced with the AgenC Studios ending by a splice, with no new render of the film.

## What we would do again

- Build frame 0 as one complete picture and never fade in from black.
- Use silent films that are in the public domain where you publish for stunts no prompt can stage, and pass the lead's face on every restyled take.
- Feed a sung take only its words, measure its sync, and continue a drifting take from its cut frame.
- Draw every on-screen word in code and count the words against the lyric.

## What we would not

- Trust a test that looks unchanged before checking which file the runner saved.
- Ask an edit model for a global change. Name each replacement.
- Leave red irises to chance in a video prompt. Say that no light comes from them, and in a wide shot say only that the eyes are dark and unlit.
- Call a cut finished because its checks pass. Run the whole pipeline once before showing it.

## Numbers

- Runtime: 164.04 s, 3,937 frames at 24 fps.
- Shots in the cut: 91.
- Images made: 110.
- Takes made: 142 (35 sung, 21 first-frame inserts, 36 drafts, 30 finals at 1080p, 6 restyled finals, 14 tests).
- Sung words drawn on screen: 201 of 201.
- Sound effects generated: 55.
