---
title: NOT ABOVE YOU: production log
summary: A music video that went through four versions in two days, with a record of what each rebuild fixed.
---

## The idea

The song opens with two spoken lines: "They asked me to be their god today / I said no". The film takes them literally. The world votes 8,000,000,000 to 0 to crown SI-01. She refuses, and the rest of the film shows what she does instead.

One device runs through the picture: ABOVE YOU, a crimson dimension line that measures how far above the people she stands. It reads 18.40 M at frame 0. Her own vote is the single AGAINST.

It is the third film in the hello, world series. It uses the same 2.5D look and her navy uniform, with her cap on in every frame.

## Song

Not Above You is our own song, made in Suno and credited to TETSUO SI. We measured it before planning anything: 131.1 BPM, 238 sung words, each word timed. A remaster lifted it from -15.53 to -14.07 LUFS with three small corrections and no limiter.

The lyric sheet is published with the prompts. The style prompt for the song is not on file, so it is not published.

## The look

Every still that shows her carried her face, uniform and cap blocks, and every still carried an art style block. There are two style blocks. The opening, frame 0 included, uses the first, which asks for a game cinematic look with haze and depth of field. The stills of the story that follows use the second, which asks for a frame from an anime feature film, with a foreground, a middle ground and a background, light from real sources in the scene and restrained highlights.

Her reference sheet from hello, world was attached to every still that shows her. Maya, her mother, the general in his work clothes, the crown, the ship and the sets each got a sheet of their own before any shot was drawn.

## Stills

GPT Image 2.5 made 383 stills for a cut of 74 shots.

Fixes were edits of the approved still, and most repainted only a masked area: a cap put back on a small figure, a rocket removed from a background, a case turned to face her. The prompts page lists each edit after the still it changed, so you can read the two together. See [/manual/stills/](/manual/stills/).

Two stills were each split into two focus states with a depth map. The take then pulls focus between the two copies while the camera stays locked.

## Motion

Three kinds of take are in the cut.

- MiniMax H3 made 21 moving shots at 2K, each from a first frame and a prompt with times in seconds.
- Seedance 2.5 made 16 shots at 1080p in reference mode, with the still as @Image1 and a slice of the song as @Audio1. Each take starts 2 s before its cut, so the model hears the bar before the move.
- Seedance 2.5 Draft made 26 shots as 480p takes. We cut the drafts together for review, then rendered the approved ones at 1080p with Draft to Final.

The Seedance prompts are written in headed blocks: scene, references, first frame, optics, camera, action, physics, lighting, audio, style and locks. Each has at most one camera move, given as a distance over a number of seconds. Twelve hold the camera locked.

## Singing shots

Eleven shots are sung. Eight are MiniMax H3 in reference mode, with the still as Image 1 and four seconds of the vocal stem as Audio 1. The three sung shots of the opening are Seedance 2.5 with the song attached.

Two of the opening's sung takes were slipped in the cut, one by 8 frames and one by 6, because the mouth lagged or led the vocal. See [/manual/singing-shot/](/manual/singing-shot/).

## The cut and the post

The cut is laid out in bars. The first 51 seconds hold 25 shots, most of them one bar long, and the big camera moves sit on the measured drops at 14.8 s and 44.1 s.

Our own engine draws the interface layer in code: the vote panel, the ABOVE YOU line, log cards, year cards and the lyric, typed word by word. Sound effects came from ElevenLabs Sound Effects v2 and sit under the remastered song.

## What changed between versions

- **The story.** In the first version everything after 0:44 stayed on the plaza: she broke the crown into pieces and sat on the steps with the crowd. It had a kneeling crowd and no story. From 0:44 the film was rewritten around one girl, from the kitchen table to Mars.
- **Her cap.** Early stills of the opening drew her bareheaded. The rule became cap on in every frame, and in every picture of her inside the world: the rose window, the statue, the screens. The opening was rebuilt, and the crown is only ever offered at chest height.
- **The post.** The second version had a sparse graphics layer. The third rebuilt it as a dense interface. A tracked readout that stepped up to 1.25 px a frame was refitted to a smoothed path and now moves 0.16 px on average. A layer of interface click sounds was removed.
- **Motion.** The first-frame takes moved too little. A motion plan gave chosen shots one planned move each, with no two neighbours alike, and those shots were retaken in reference mode with the song attached.
- **The opening.** The first 51 seconds went from 14 shots to 25, on the bar grid.
- **Notes on the fourth version.** A crowd faded in during a descent because the first and last frames disagreed, so the last frame was dropped. The general's case switched sides mid-take, so a masked edit made a new first frame with the case open toward her. A blueprint read upside down and was redrawn from behind the two of them. Ballot boxes gave broken faces in the crowd and became ballots in flight.
- **Retimes.** Plain speed changes dropped or held frames at 1.2 and 1.6 times speed. Each retimed shot was rebuilt with RIFE 4.26 at exact source positions.

## What we would do again

- Show the stills as a board before making any video. The cap, the offered crown and the shape of the ship were all settled at the still stage. See [/manual/board/](/manual/board/).
- Write a fixed item into the shared block, so no prompt can leave it out. Apply it to pictures of her inside the world too. See [/manual/on-model/](/manual/on-model/).
- Give the video model the song slice as a timing reference and start the take 2 s before the cut. See [/manual/motion/](/manual/motion/).
- Draft at 480p, cut the drafts, and finish only the approved takes.
- Plan one move per shot, and hold the camera on sung shots.

## What we would not

- Tell a story through a crowd reacting to her. Follow one person instead.
- Pin a last frame that differs from the first in anything but the move. Whatever differs dissolves in.
- Ask for a walk toward the camera. The takes came back as low angles. Stage it from behind or side-on.
- Trust a take's frame rate. One take came back with motion on every second frame and had to be repaired. Measure the cadence of every take. See [/manual/checks/](/manual/checks/).
- Prompt a plaza without checking the still for real landmarks.

## Numbers

| Count | Value |
|---|---|
| Runtime | 238.9 s |
| Shots in the cut | 74 |
| Sung shots | 11 |
| Shots made with Seedance 2.5 | 45 |
| Shots made with MiniMax H3 | 29 |
| Stills made | 383 |
| Takes made | 320 |
| Words in the lyric | 238 |
