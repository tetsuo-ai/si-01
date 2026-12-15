---
title: ZERO, ONE: production log
summary: A 96-shot music video drawn from reference sheets in one overnight run, worth reading for how the story's rule was put on screen in the first two seconds and how riding shots go wrong.
---

## The idea

A song sung by an SI who asks not to be turned off. The film gives that one object: an orange pendant switch with a rocker marked O and I. Unit 01 lives in a glass cell under it. A night operator lets her ride out for three hours before the order to switch her off comes due, as far as an orange band on the coast road that marks the reach of the switch.

The first treatment was read by four critic passes while the first sheets were being drawn. They found it replaying shots from an earlier film of ours, its three rules never shown on screen, and a third act with nothing left to decide. The board was rewritten twice. The third version is the film.

## Song

Zero, One is our own song, credited to TETSUO SI. It runs 158.76 seconds at 127.985 BPM. We split it into stems, transcribed it with four passes and aligned every word, so each shot could be placed on a line and each sung take could be fed its own slice of the vocal. See [the song](/manual/song/).

## The look

The film uses the hello, world look: 2.5D anime with painterly three-dimensional shading. She is drawn in her second design, with golden-amber eyes and one chrome arm, the right. One file holds every description: her face, her cap, her arms, four outfits, the switch, two motorcycles and the riding posture. Every prompt is assembled from it, so no two shots disagree. See [on model](/manual/on-model/).

## Stills

Nothing was drawn before its references existed. The stills were drawn from 30 sheets: three outfit sheets, two cast sheets, the switch, two motorcycles, eight riding views and 14 place paintings. Each still names its attached sheets one by one and says what to take from each.

All stills were made in GPT Image 2.5 at 2048 by 1152. Review passes then checked every still against its text. Most fixes were edits of the still, and a smaller number were redrawn. The catalog holds 85 still prompts and 52 edits. Pairs that must line up to the pixel were made the same way: the switched-off frame is an edit of frame 0, and the last frame of five shots is an edit of the first. See [stills](/manual/stills/).

## Motion

62 silent takes ran in Seedance 2.5 from the still as first frame. Each was drafted at 480p, and the accepted draft was finished at 1080p. Five of them carry a last frame as well, for an exact change: the ring turning red, the tyre stopping on the band, the skyline turning gold. Frame 0 is a silent MiniMax H3 take at 2K. Three shots are stills: one is held frozen and two get a slow push made in code. See [motion](/manual/motion/).

Takes that held one frame in four were rolled again.

## Singing shots

26 takes are sung. Each is MiniMax H3 at 2K in reference mode with the still and four to six seconds of the vocal stem. Where a take starts before its line, the lead-in of the slice is muted so her mouth stays closed until the word. Two takes were measured as lagging the vocal, by 0.021 and 0.025 seconds, and the cut corrects for it. See [the singing shot](/manual/singing-shot/).

One sung take was rolled again twice and came back with audio that was not the vocal. The first take stayed.

## The cut and the post

The cut is built by a script from the board: 96 shots on the song. In-points sit on measured event frames, not on take starts. The thumb press, the guard lifting and the ring turning white each land late inside a generated take, so nine takes enter between 0.83 and 1.79 seconds in. The sunrise take plays at three times its speed so the whole gold curtain falls inside its slot. See [the cut](/manual/cut/).

The post layer has a reason to exist in the story. It is the system that watches unit 01: a transcript of every sung word, a route map, a clock and the order's countdown. All of it ends on the frame where the ring on the switch goes dark. See [post](/manual/post/).

## What changed between versions

- The story changed before any picture. Frame 0 became the switch thrown four times on the song's first four hits. The order moved onto a printer strip. The pendant lost its cord and cradle, because a switch on a coiled cord read as a telephone.
- She rode side-saddle in two shots and sat square to the camera on a side-on motorcycle in a third. The text had asked for a lean toward the lens, and the model turned her body to the camera. New wording and new stills put her astride.
- The garage start was framed from in front of the handlebars, with her hand reaching in from the wrong side. It was restaged over her right shoulder.
- Two riding shots read as the motorcycle travelling sideways. In the first, the motorcycle sat side-on while the road bent away into depth. In the second, a front three-quarter view had her chest square to the lens and the tail swung out. A check of every riding shot found two more. All four stills were corrected, the takes were made again, and only the changed frames were joined into the delivered film.
- One riding reference sheet carried a twisted chest. Stills drawn from it carried the same twist.

## What we would do again

- Put the story's rule on screen in the first two seconds. Nothing later needs explaining. See [the board](/manual/board/).
- Draw every person, object and place as a sheet, then draw every frame from the sheets.
- Have the story attacked before the shots are drawn. Here the sheets started before the critics reported, and the switch, the hall and the band were drawn again after the rewrite.
- Make the second frame of a pair by editing the first.
- Cut on the event inside a take.
- Give the graphics a place in the story and a frame on which they end.

## What we would not

- Draw a side-on vehicle on a road that bends into depth. Draw the road parallel to the vehicle. See [checks](/manual/checks/).
- Use a riding reference without checking it for a twisted pose.
- Ask for a lean toward the camera on a side-on rider.
- Publish a transcript as the lyric. The words in this film were transcribed from the record and a few are uncertain, so the catalog leaves the lyric out.

## Numbers

- 96 shots in the cut, 163.25 seconds with the ident
- 92 takes on the board: 62 silent in Seedance 2.5, 26 sung and 1 silent in MiniMax H3, 3 stills
- 30 reference sheets behind the stills
- 186 stills and frame edits on disk
- 202 video takes generated
