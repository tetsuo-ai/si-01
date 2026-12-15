---
title: WHAT YOU BRING: production log
summary: A 108-second monologue in which SI-01 speaks to the lens and real footage backs each claim, worth reading for how one lip-synced take is carried under a cutaway.
---

## The idea

One question, one speaker. SI-01 is asked what holds people back and answers the viewer directly for 103.5 seconds. Each time she makes a claim about what people can do, the film cuts to real footage of people doing it: flying, launching, painting, forging, surfing. Her own shots hold the pictures for her lines. The archive is the proof.

The voice and the music under it are one recording, and every time in the cut is a time in that recording.

The film has nine chapters, from "What holds you back" to "The gift". It closes on the 4.5 second studio ident, which brings the runtime to 108.0 seconds.

## The look

The film uses the look block of [hello, world](/films/hello-world/): premium 2.5D anime cinematic. One sentence was added to its end, asking for a poster-grade key visual in every frame. Her ID block comes from the same film, with lines added for this one: she carries no sword, the cap stays on, and she is the only person in the picture.

Every still took the same three reference pictures: her sheet, a close-up of her face and cap, and one still from hello, world for the look only. Each prompt opens with one line per picture that says what to take from it and what to ignore. The sheet line says its grey backdrop and layout are not used.

## Stills

The 19 stills are GPT Image 2.5 at 2048 by 1152, one for each take of her. Three were made a second time with tighter framing, which brings the count to 22.

The opening still was built to be frame 0. Her face fills the right two thirds of the frame, her eyes are lit from below so the cap's visor does not shade them, and the left third is open for type. The second still looks straight down at her face on a mirror of water. These two carry the first ten seconds.

The other stills each hold one image for one line: empty seats for the fear of an audience, a chained gate with no wall for permission, a glowing die for how she picks a word, a glass bird in an archive of glass birds for keeping every version.

## Motion

Every take is MiniMax H3 at 2K, with the still as the first frame. There are 19 takes, from 4 to 11 seconds long, and all 19 are in the cut.

In six shots she does not speak: the stage, the gate, the fingertip on the water, the marble wave, the lanterns, the wheat field. Those takes were given the full recording as audio, voice and music together, and the prompt says nobody speaks on camera. The motion follows the mood of the sound.

## Singing shots

Nothing is sung here, but the method is the one we use for a sung shot. Each talking take was made from the start of its shot, with the slice of the voice stem that begins at that moment in the recording. The stem came from Demucs. The prompt names her as the only speaker and says her lips stay closed while the audio is silent.

Two takes run under cutaways. In the chapter on keeping every version, she begins a sentence, the film cuts to three archive shots, and it returns to her for the end of the sentence. That is one 10 second take, used twice. The last line of the film works the same way with one 11 second take. Her lips never restart in the middle of a sentence, because the take never stopped.

See [the singing shot](/manual/singing-shot/).

## The cut and the post

The cut has 40 shots: 21 of her from the 19 takes, and 19 archive shots from 17 sources. She is on screen for 74.8 of the 103.5 seconds. Each archive shot is cut on the words it answers, and the cut list carries those words beside every row.

The overlay is drawn in code. It sets her 268 words on screen as she says them, with the newest word in crimson. It tags every archive shot as real footage and says what it shows. For her lines about how she picks words, it shows real numbers: we ran Llama 3 8B Instruct locally on her own sentence, stopped before the last word, and drew the model's odds for what comes next. The word she says, "word", was fifth at 3.5 percent. The two most likely words tied at 10.3 percent.

## What changed between versions

The talking shots were first made on a video model that is not built for speech. It moved the speech in time, or returned silent takes. We made every shot again on a lip-sync model.

The first opening still was off model for its lead. We replaced it with a still built for frame 0.

The first opening still showed a wardrobe error once the take pulled back, which the still had kept out of frame. We remade the shots with tighter framing, with new stills and new takes on the same edit and the same overlay.

Three stills were then made again with tighter framing, so that no take had room to pull back to something the still did not show.

We tried a film-print finish with grain. It tanned her skin and turned her crimson eyes amber, and grain alone still dulled the irises. The picture ships clean.

H3 pushes in on a close-up, so her face ends larger than in the still. We placed the overlay again from face positions measured in the takes, and kept its top line off her cap.

## What we would do again

- Send anything spoken to a lip-sync model from the first take.
- Make each talking take from the start of its line, and let one take run under the cutaway. See [the singing shot](/manual/singing-shot/).
- Build the first frame as its own still: her face, lit eyes, room for type. See [stills](/manual/stills/).
- When she says something about the real world, show the real thing and cut it on the word. See [the cut](/manual/cut/).
- Put real data on screen when a line is about data.

## What we would not

- Put a film-print finish on an anime picture without checking her eyes at full size. See [checks](/manual/checks/).
- Place graphics from the still. Measure the take. See [post](/manual/post/).
- Frame a still wider than the wardrobe allows and trust the take to hold the framing. See [on model](/manual/on-model/).

## Numbers

| | |
|---|---|
| Runtime | 108.0 s |
| Shots in the cut | 40 |
| Shots of her / archive shots | 21 / 19 |
| Stills made for the released version | 22 |
| Takes made for the released version / in the cut | 19 / 19 |
| Over all passes | 86 stills, 97 takes |
| Seconds she is on screen | 74.8 |
| Spoken words drawn on screen | 268 |
