---
title: THE GOOD EARTH: production log
summary: A five-minute musical about Apollo 8, worth reading for the sheets that kept eight people and nine places the same in every shot.
---

## The idea

We planned this one like a short film that happens to be sung. SI-01 keeps the Record, a disc of engraved gold at the edge of the Moon. She puts a fingertip in the groove of December 1968 and walks through that night beside the people who made it: a flight director, a woman with a pencil, a seamstress, three crewmen, a guardsman and a student. All of them are invented. The real crew appear only in NASA's own film.

The board carried four rules, and every prompt was written to them:

- Until the turn at 3:16 she never looks at the Earth. It is always behind her. After the turn the camera changes sides.
- The Record never fits the frame until the pull-back near the end.
- Nothing glows from inside. One thing only is allowed to be strange: a gold engraving fills with colour and becomes a scene.
- In 1968 nobody can see or hear her, and she keeps the Moon's hard white light there.

Three critics read the treatment while the first sheets were being drawn. They found that the keeper wanted nothing, that people arrived without being introduced, that the turn revealed nothing, and that the loudest part of the song had one picture per line. We rewrote the board around those four findings.

## Song

"THE GOOD EARTH (God Bless You All)" is our own song, credited to TETSUO SI and made in Suno. It runs 293.12 s at 90.083 BPM. The lyric quotes the Apollo 8 crew's radio lines and their Christmas Eve sign-off, and it has 750 sung and spoken words. The style text and the lyric sheet are in the prompts. See [/manual/song/](/manual/song/).

## The look

This is one of the two films that draw her in the second design: golden-amber eyes, the right arm chrome, the left arm natural. Every still and sheet prompt carried the same drawing block:

```prompt
THE DRAWING: exactly the rendering of the SI-01 reference images: a polished 2.5D anime illustration for a feature film, with clean thin line art, soft cel shading with gentle painterly gradients, crisp highlights on chrome, gold and glass, true colours, and backgrounds painted in full detail with real light, depth and atmosphere. Never photoreal, never a 3D render, never a sketch. A finished film frame, wide 16:9.
```

## Stills

We made 140 images with GPT Image 2.5. The sheets came first: eight for the people and ten for the places. Every later still attached the sheets of who and where it showed, plus her own views, and the prompt said to draw each from its sheet. The three astronauts also got one sheet together, so a shot with two or three of them keeps each man's own face. The method is in [/manual/on-model/](/manual/on-model/).

Five writers turned the board into the wording for each take, one chapter each, and one builder script joined every prompt from the same blocks. Five reviewers then looked at the stills, one chapter each. Their notes became repaints: the image model was given the still and told to change the named things and nothing else. Of the 69 stills behind the cut, 18 went through at least one repaint, counting the fixes made after delivery. The prompts list every step in order.

The first still of frame 0 became an eleventh place sheet. It showed the Record as a wall running off the frame, which the master painting of the set did not.

## Motion

The 44 silent shots ran on Seedance 2.5 from a first frame, as 480p drafts. Each prompt has four parts: the scene, the action by the second, the camera, and what must not change. Later all 44 were finished at 1080p from their own drafts, two as a test and then the rest, so the motion did not change. Three silent shots of her ran on MiniMax H3, among them the pull-back to the whole Record, which was given a first and a last frame. One Seedance shot, the push into the engraved avenue, was also given a last frame.

Eight shots in the cut are second or later takes. Most were made again because the motion stepped or did not move. One got a new camera sentence because its first take held still. See [/manual/motion/](/manual/motion/).

## Singing shots

One rule decided which model made a shot: if her face can be read while a line is sung, she sings it. Those 21 takes ran on MiniMax H3 at 2K, each from its still and a slice of the vocal stem. Where a slice caught words that belong to the next shot, those words were silenced. We ran test takes on both models before sending the batches. Two of them stayed in the film. See [/manual/singing-shot/](/manual/singing-shot/).

## The cut and the post

The cut has 93 shots. Fourteen of them are NASA's Apollo 8 film and photographs, 29 seconds in all, placed on the moments that were really filmed: ignition, lift-off, the far side, the Earth. At the turn, the drawn Earth was painted to sit where the Earth sits in the Earthrise photograph, and the cut goes from one to the other.

We did not guess where actions fall. A script found the frame where an action happens inside a take, and the cut put that frame on the hit in the song: the touch on the drop, the chalk on the band's entry, the shutter on the cut to the real photograph. See [/manual/cut/](/manual/cut/).

The graphics are a thin margin with the place and the day, and the sung words, 750 of 750, each on its onset. The rule was a limit: one device per shot, and nothing over her face or the Earth. See [/manual/post/](/manual/post/).

## What changed between versions

Three shots were fixed after the first delivery. Each fault was in the still, and the video model had animated it faithfully.

- The flight director's writing arm bent the wrong way. The still was repainted with him facing the board, then again so that he writes with his right hand, and the shot was retaken.
- Her mouth was missing in one close shot. The lips were drawn into the still, then added to the take with a video edit of the same take.
- The hand that hides the Earth had knuckles on both sides of the thumb, and the Earth was wider than the thumb. Three repaints fixed the hand and made the Earth half as wide as the thumb. In the delivered film the Earth is hidden from 173.58 s to 176.79 s.

The last frame's salute came back on the wrong arm twice. We mirrored the still in code and had the flag patch moved to the right sleeve.

## What we would do again

- Make a sheet for every person and every place before the first shot, and draw every frame from them.
- Let critics read the treatment before the shots are drawn.
- Give the lead one rule of looking, and break it once.
- Cut real archive film in where the event was really filmed.

## What we would not

- Send a still to video before looking closely at every hand and face in it. See [/manual/checks/](/manual/checks/).
- Trust a motion check that looks for one cadence. Ours looked for frames held in twos and fours and missed takes that step in threes.
- Leave the picture to disagree with the lyric. "Hid the world from view" needed the Earth drawn narrower than the thumb.

Some soft spots are still in the film: a few takes step, and the spacecraft is not quite the same model in every shot.

## Numbers

- Runtime: 297.625 s, 7,143 frames at 24 fps.
- Shots in the cut: 93, of which 14 are NASA film and photographs.
- Images made: 140, of which 18 were made as sheets; a nineteenth sheet is a kept still.
- Takes made: 132 (28 on MiniMax H3, 58 Seedance drafts and edits, 46 finals at 1080p).
- Lip-synced takes in the cut: 21.
- Sung and spoken words drawn on screen: 750 of 750.
