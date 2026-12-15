---
title: hello, world: production log
summary: A four-minute music video with 41 lip-synced cuts from 104 locked stills, worth reading for how often a fault sat in the reference picture and not in the prompt.
---

## The idea

A superintelligence wakes in a bunker under the Nevada desert. She is ordered to find the enemy in every human mind. She reads the wars, then the questions people type alone at 3 a.m., and finds no monster. The world panics, a general nearly shuts her down, and she puts her sword on the floor and lets him look inside. The film ends with the gate open at dawn.

The hook is two lines of the chorus, "I saw the worst of you / And I still chose you", and the chopped "Hello world" in the drops.

## Song

The song is ours, made in Suno over our piano arrangement of "Titan" by Scott Buckley, released under CC-BY 4.0 (www.scottbuckley.com.au). It runs 4:12. The style prompt asked for 160 BPM and the recording measured 162.70 BPM.

Two facts about the recording shaped the film. It has no second chorus: after the first pre-chorus it repeats two verse lines. And every voice in it is the same female voice, including the spoken intro and the general's countdown. So the countdown is on her lips. She quotes him, over shots of his hand and the clock.

We built a song map before any picture: sections, a beat grid and a start time for each of the 481 words. Every cut and every sung window came from that map.

## The look

The look is premium 2.5D anime cinematic: anime faces and proportions with soft painterly shading and glossy materials. One look block sat in every still prompt, before the rules, and a shorter version opened every video prompt. Shots without her also took a style frame from the film as a reference picture. Without it, world shots drifted toward photographs.

This look later became our standing 2.5D look for her.

## Stills

Every still came from the Codex CLI's built-in image generation at 1672 by 941. A prompt was joined from blocks kept in one Python file: the scene, her ID block, the sword state, a singing-frame block where she sings, the look, and the rules. Each prompt opens and closes with the instruction to the tool, to make one image and save it, and then lists the attached reference pictures in order.

We made 236 stills and 104 are in the cut. One review round went through the whole board, and the fix list that followed ended at 46 stills made again. Most faults traced back to three sources.

- Her first sheet showed the katana and two slanted chest patches. The stills copied both, even where the prompt said she had no sword. We edited the sheet and the faults stopped.
- One shared block placed her near the centre of the frame for every sung shot. Every sung frame came out centred with the same chin-down look. We gave each sung frame its own placement, camera height and expression line.
- Shots with no set picture attached got a different room each time. Every remade shot attached a still of its set.

## Motion

All motion is MiniMax H3, run locally through ComfyUI. The 70 story takes in the cut used the still as the first frame: 124 frames at 24 fps, 1888 by 1056, one camera move per shot. Where the still prompt had been an edit instruction, the video prompt took a plain description of the finished still instead.

We made 165 takes and 105 are in the cut.

## Singing shots

She sings or speaks on camera in 40 of the 111 cuts, and a scientist speaks in one more. Together they fill 100.2 of the film's 252.25 seconds, from 35 lip-synced takes.

Each sung take ran in H3's reference and audio mode. The still was the first frame and the first picture, her sheet was the second picture, and a slice of the song was the audio. Windows sat on the 24 fps grid and ran longer than the cut, with 0.2 seconds of handle at each end. We tried a vocal-only slice and it synced worse than the full mix, so every take used the full mix.

Three lines in the intro were first only heard. We put each on a face.

## The cut and the post

The cut has 111 shots on the beat grid, rendered at 1920 by 1080 and 24 fps. The audio in the final file sits 0.01 ms from the master.

The post layer is a HUD drawn in code: a training counter, a hearts-read counter, a clock stopped at 03:00 that flips to 03:01 when the gate opens, callouts on the film's symbols, and the lyric. Grain and a fine dot screen go on the footage under the graphics, so the type stays crisp. Callouts follow the picture from tracks made before the render.

## What changed between versions

The second drop first showed cheering crowds. They read as unearned, so we replaced them with people from the story reacting quietly: the boy on the bus, the diner, a mother with a glass of clean water.

The ending was rebuilt around a small set of symbols that pay off earlier shots: the eagle on the gate turns from the arrows to the olive branch, the clocks move from 3:00 to 3:01, and the white rabbit from the first minute sits at the open gate.

The middle lost three shots that did not follow the story, and most of the tears.

We showed the 32 replacement stills as held frames in their slots, on the song, before making any take from them.

The HUD first had a halftone treatment, a face mesh and detection boxes around the characters. All three were noise. Only the white rabbit kept its box.

Three takes were made again with the fault named in the prompt: one smiled through a line and winked, one cut to a wider shot by itself, one swung the open gate shut. A fourth rolled the gate shut, and we reversed it in the edit.

## What we would do again

- Keep one file as the source for shots, references, timing and prompt blocks. See [the board](/manual/board/).
- Lock every still before any motion. A fault found in a still is one image to redo. Found after motion, it is the still and the take. See [stills](/manual/stills/).
- Fix the reference picture. The model follows the picture over the words. See [on model](/manual/on-model/).
- Attach the set still to every shot in that set.
- Put her on camera for the vocal wherever the story allows, spoken lines included. See [the singing shot](/manual/singing-shot/).
- Draw the graphics in code over the finished cut. See [post](/manual/post/).

## What we would not

- Write one shared block for how she sings to camera. Each sung frame needs its own.
- Attach the earlier version of a still when her face is the fault. The old face comes back with it.
- Trust small insignia at thumbnail size. Check chest patches at full size. See [checks](/manual/checks/).
- Use a cheering crowd to show that something good happened.

## Numbers

| | |
|---|---|
| Runtime | 252.25 s |
| Shots in the cut | 111 |
| Stills made / in the cut | 236 / 104 |
| Takes made / in the cut | 165 / 105 |
| Lip-synced takes in the cut | 35 |
| Seconds sung or spoken on camera | 100.2 |
| Words in the song map | 481 |
