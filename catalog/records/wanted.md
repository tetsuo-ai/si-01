---
title: WANTED: production log
summary: A 128-shot duet in a photographic look, worth reading for how every sung shot was locked to the song's own vocal and what a reference still carries into a new shot.
---

## The idea

A duet between a bounty hunter and the escaped SI he is paid to bring in, set among Jupiter's moons. He takes the contract, finds her waiting at a noodle stand on Io with two cups poured, and chooses not to shoot.

She is SI-01, photographed like a real woman. In the lore the film is one of the futures she computes at 3:00 in hello, world.

## Song

The song began as a piano piece: the Allegretto from Beethoven's Seventh Symphony in Liszt's solo piano transcription, played again from the public-domain score. The piano recording went into Suno with a style prompt and the duet lyric. The song runs 253.2 seconds at 149.4 BPM.

Before any picture was made we mapped it: vocal and instrumental stems, a word-level transcript and every beat. The pitch of the vocal stem told us who sings each line. His vocoder voice sits at about 70 to 150 Hz and hers at about 230 to 470 Hz. See [the song](/manual/song/).

## The look

The first stills were drawn as late-1990s cel animation. Once the intro and the first verse existed in that look, the film was switched to photographs: a live-action science-fiction noir on 35 mm film with anamorphic lenses. One look block opened every still prompt, and one cast photo per lead locked the faces. She wears her navy officer's uniform and cap.

## Stills

All 128 shots were made as stills first and placed in their slots on the song, so the whole film could be watched before any motion existed. Each prompt was assembled from the look block, the cast blocks, the scene text and a rules block. Sung frames carried a block asking for an open mouth, with the camera, her placement and her expression written per shot.

Two review passes at full size redid 26 stills in three rounds. 81 of the stills then got a local 8K detail pass: Real-ESRGAN, FLUX.2 dev in tiles, a weaker pass over the eyes and a colour match back to the still. See [stills](/manual/stills/) and [on model](/manual/on-model/).

## Motion

Every shot starts on its own still. For the first 40 seconds, shots without singing were drafted in Seedance 2.5 at 480p and finished at 1080p from the approved draft. The rest of the film was drafted the same way. Then the 65 shots still on drafts were remade in MiniMax H3 at 2K from their stills, in one run. Six more shots were made in Seedance 2.5 at 1080p during the fix round. One of them, the round sliding into the revolver, uses a first frame and a last frame. See [motion](/manual/motion/).

## Singing shots

45 shots have a voice on camera. 43 of them are MiniMax H3 at 2K in reference mode: the still as the first image, the singer's cast photo as the second, and a slice of the vocal stem as the audio. The slice is muted wherever the voice is silent inside the shot's slot, so the mouth moves only on its own line. Two shots in the first verse are Seedance 2.5 in reference mode.

In the main batch each take starts half a second before its slot. Where a take's mouth ran ahead of the voice, the picture was slipped by whole frames. See [the singing shot](/manual/singing-shot/).

## The cut and the post

The cut is frame-exact on the song: 128 shots and 127 cuts. In the drum sections the cuts sit on the kick, and section changes get a cut.

The finish was written in Python: a balance per shot, a film grade, grain, halation, bloom and anamorphic streaks that stay off faces. The graphics are drawn in code: location titles, the bounty counter, the hunter counter and DEAD OR ALIVE on the hooks. Lettering that came out misspelled in the footage was redrawn and tracked to its surface.

106 sound effects were generated with ElevenLabs, checked for stray music and voices, placed on their frames and panned to their sources. The delivered film measures -12.03 LUFS and -1.66 dBTP. See [the cut](/manual/cut/) and [post](/manual/post/).

## What changed between versions

- One shared block had every singer face the camera, and the sung frames came out identical. Each sung shot got its own camera, placement and expression.
- A reference still of the docked cockpit put a rainy dock outside the canopy in deep space. The prompts now state what each window shows, and the reference is described as interior only.
- Her cast photo dressed her in the laboratory shots, where she is still being built. A costume block replaced the uniform for those three shots.
- In the first chorus his sung shots sat in the gaps between his lines. Swapping them with their cutaways put his mouth on his words.
- Cuts snapped to the beat grid often fell between kicks. They were moved: 85 of 87 cuts in the drum sections now land on a kick, up from 36.
- The 8K pass gave every face red irises, because its prompt named her eye colour and ran on every tile. The prompt now names nothing that belongs to one person, and the eyes take their colour back from the still.
- In the draft cut a round was pushed into the side of the revolver, her cuffs came off with no cause and a ship flew sideways. Those shots were remade from edited frames. 14 frame edits ran, and 12 shots in the film come from that round.
- A 2.39 letterbox cut off heads, cuffs and screen text, and it was dropped. Grain was cut by 40 percent. Lyrics over the whole picture were dropped. Typed text stays only where a log is being recorded.
- The studio ident was replaced by an amber CRT ident. Only the ending was encoded again and joined to the finished film.

## What we would do again

- Make every still first and watch them on the song before generating motion. A still is faster to change than a take. See [the board](/manual/board/).
- Decide who sings each line from the isolated vocal, then check every sung slot against it. See [checks](/manual/checks/).
- Pin an exact action with a first frame and a last frame.
- Match every upscale back to its approved still, overall and by region, and let a script fail the ones that drift.

## What we would not

- Reuse one reference still across places without saying what must differ. A reference carries its place, framing and costume with it.
- Trust beat-snapped cuts without finding which beats the kick is on.
- Build the slideshow preview from a concat list. It cut a frame early at 81 of 127 cuts. Pipe raw frames and tag the output BT.709.
- Use a generated take's own sound without listening to it. Most of them carried generated music.
- Run the 8K pass on stills with lettering without reading the result. On the opening hologram it turned the D of DEAD into a B.
- Run the 8K pass on every still. It was stopped at 81 of 128, and at delivery size a 4K pass looked the same.

## Numbers

- 128 shots in the cut, 258.67 seconds with the ident
- 173 stills in the photo set: 128 in their slots, 45 rejected or tests
- 81 stills given the 8K detail pass
- 45 shots with a voice on camera
- 267 video files on disk, with drafts, retakes and tests
- 106 sound effects
