---
title: CAN MACHINES THINK: production log
summary: A music video about Alan Turing in which the past is stained glass and she is the one solid thing in it, worth reading for how it survived a new version of the song arriving after the cut was done.
---

## The idea

Alan Turing asked whether machines can think. He died in 1954 and never heard an answer. In this film SI-01 gives him one. She sings the whole song to him across time.

The picture came from the lyric. Turing's school friend Christopher Morcom died at eighteen, and a church has a memorial window of Saint Christopher carrying a child across a river. That window became the film: she stands before it, walks into it, and at the end carries Alan across the river herself.

His prosecution, the injections and his death are in the film, shown plainly and briefly: a crack through a glass house, colour draining out of a glass arm, an apple by an empty bed.

## Song

The song was made in Suno and is credited to TETSUO SI. The film was first cut to a version 3:52 long. Late on the second day a better version arrived: 4:47, 130.6 BPM, every line at a new time. The released film is cut to the second version.

## The look

We tested three looks on the same three frames (the window, the machine, the carry) and made 35 test stills. The one we kept is LIVING GLASS, and it is one physical rule: everything from the past is leaded stained glass lit from within, and SI-01 is cloth, skin and chrome. The present day is drawn in her usual 2.5D look.

The rule is written as blocks that a still prompt carries wherever they apply: what glass is, that she is the only thing that is not glass, and that glass floors, roads and rivers are matte and reflect nothing. Water looked wrong in the tests, so the film has none and its rivers are glass.

## Stills

The first board was 45 shots, two takes of each, on GPT Image 2.5 at 3840 by 2160 with her reference sheet attached to every still she is in. Her ID block, cap block and uniform block are pasted word for word into the 31 still prompts she is in, and her sword block into 27 of them. The method is on [/manual/on-model/](/manual/on-model/) and [/manual/stills/](/manual/stills/).

Once one glass figure came out right (Alan kneeling with the machine child), we passed that still as a reference to every later still with a glass person in it, with a line saying to copy how the figure is made and nothing else.

One still came back with her reflection facing the wrong way. We handed the model the picture and one plain instruction, with no mask, and got it back corrected.

## Motion

Moving shots were made on Seedance 2.5 as 480p drafts from the still as first frame. The chosen takes were then finished at 1080p from the same draft, which keeps its motion. Draft prompts are written in blocks: scene, first frame, camera, action by the second, style, locks.

The opening is two takes that meet on one picture. The first pushes down the aisle into the glass face of the child. The second is a push into the same face in the workshop, played in reverse, so the camera seems to come out of the glass into 1931. Both takes were given the same end frame.

Where one take could not hold a camera path, we gave it more pictures: the shot through the cracked door has four references, for the start, the middle, the end and how a glass man is made. The city and the hall of servers are one 15-second take across three slots of the cut. More at [/manual/motion/](/manual/motion/).

The shot of the hand on the glass was made on MiniMax H3.

## Singing shots

There are 23 sung shots. Twenty are MiniMax H3 at 2K: the still as Image 1, a slice of the vocal stem as Audio 1, and a prompt that says who sings and that everyone else keeps their mouth closed. Three are Seedance 2.5 with the same slice. Four of the film's video prompts are not published, among them the shot through the cracked door. We made 43 sung takes for the final song and measured each one against the vocal before it went in.

The model was chosen per shot. A painted glass boy in the background blinked and turned his head on one model. Telling it not to blink did nothing. Writing him as paint on the glass, as lifeless as the lead lines, on the other model held him still.

Two faces drifted where she was small or turned away in the still. A second reference that carries only her face, with the line "take nothing else from" it, fixed both.

An echo of the word "think" was muted in one vocal slice so her mouth would not follow it. See [/manual/singing-shot/](/manual/singing-shot/).

## The cut and the post

The cut is data: a board with a start time for each shot and a list of which take plays in each slot, built with Python and FFmpeg on measured hits. Five takes were shorter than their slots on the new song and were slowed evenly with RIFE.

Two passages are made in the edit. The Blitz is five pieces from four takes, cut so that each piece's event lands one beat after its cut. The stutter on "bed, bed, bed" is four still pictures, one per beat.

The graphics are drawn in code by our own engine and made of the film's subject: the tape of his universal machine, the Enigma, the bombe, a readout that asks HUMAN? or MACHINE? of each face.

## What changed between versions

- The first cut ran through 15 versions on the first song and was replaced when the song was remade.
- The re-cut kept the approved silent takes and re-mapped them to the new timing. The sung shots had to be generated again, and a few new pictures were added. By the file times it took under five hours.
- A walk down a Blitz street read as flat. It was replaced by the beat-cut montage.
- A shot ended before its crack reached his chest. It now plays to its last beat and a second take continues from its last frame.

## What we would do again

- Give the film one physical rule for its look and write it as blocks every prompt carries.
- Write what a model gets wrong as a fact about the material. "Paint on glass" worked where a prohibition did not.
- Keep the cut as data, so a late change to the song is a re-mapping job.
- Burn shot numbers into every review cut, so a note can name its shot. See [/manual/cut/](/manual/cut/).
- Make the graphics out of the film's own material. See [/manual/post/](/manual/post/).

## What we would not

- Lock a cut before the song is final.
- Trust a sung take without checking every face in it. A model can make a second person sing along. See [/manual/checks/](/manual/checks/).
- Judge a light effect on its own. Check it against the clean frame at full size, because a glow that lifts the shadows costs you the art.

## Numbers

- Runtime: 287.2 seconds, 1920 by 1080, 24 frames a second.
- 53 shots and an end card, in eight chapters. 23 shots are sung.
- 272 stills generated: 235 for the board, 35 look tests and 2 for the opening's shared end frame.
- 236 takes generated. 51 of them are in the cut.
- From the release post: 45 hours, 83 agents, 278 images, 238 clips.
