# A talking shot

Put a spoken line on her face: make the line before the picture, show one face while it is spoken, make the take from the line, measure it, and cut its sound only where it is silent.

## The short version

- Make the voice line before the picture. The take is made from the line, never the line fitted to a take.
- Give each line to the face whose voice it is.
- Show one face while a line is spoken. A lip-sync model moves every mouth it can see.
- Send the still and a slice of the line to a lip-sync model. A video model that writes its own sound moves the speech in time.
- Write what she does between the words: where she looks, when she breathes, where she pauses.
- Check the take on its own sound: the lag against the line, every mouth in the frame, the last word.
- Cut a talking take's own sound only where it is silent, and fade every edge.

## Lines that go on a face

A spoken line goes on a face the way a sung one does in [A singing shot](singing-shot.md). [hello, world](https://si01.agenc.ag/films/hello-world/) puts her on camera for 40 of its 111 cuts, sung and spoken, and a scientist speaks in one more. Three lines of its intro were first only heard, and each was then given a face.

The voice decides whose face. Every voice on that recording is the same female voice, the general's countdown included, so the countdown is on her lips: she quotes him over shots of his hand and the clock.

[ATTENTION IS ALL YOU NEED](https://si01.agenc.ag/films/attention-is-all-you-need/) speaks its verses and sings its chorus. Its 34 shots of her speaking or singing to the lens ran on MiniMax H3 at 768P, each from its still and a slice of the song's vocal stem. Measured from each take's own sound against the stem, 32 held the vocal for 95 to 100 percent of their length. Two held 92.6 and 70.2 percent and were kept.

[WHAT YOU BRING](https://si01.agenc.ag/films/what-you-bring/) is one speaker answering the viewer for 103.5 seconds, and she is on screen for 74.8 of them. Its 19 takes are MiniMax H3 at 2K. In six of them she does not speak: those takes were given the whole recording, voice and music, and their prompts say nobody speaks on camera.

Her file says her voice is a soft, warm, unhurried alto, American, and that she never raises it ([how she behaves](../character.md)). The kit ships no voice of hers. When your film needs her to speak and nothing you have carries her voice, design one. The commands on this page are [the kit's](https://si01.agenc.ag/kit/) script, run from inside your film folder: `si01.py` stands for `python3` and [the script's full path](https://si01.agenc.ag/kit/#from-a-terminal). This one writes the request for ElevenLabs voice design:

```
si01.py build voice --model voice-design --line "We don't." --set describe="A soft, warm, unhurried alto, an American woman in her late twenties who never raises her voice."
```

In a film folder, `si01.py order voice --design` writes that request as an order, from the description in film.json (`"voice": {"describe": "..."}`), with `voice.sample` or else the film's lines as the words it speaks. Voice design returns three previews. `si01.py pick voice FILE` makes the one you choose the film's voice, and every line without a voice of its own is then spoken in it.

## The line comes first

The line is made, checked and placed before any take is made from it. In a music video it is part of the song. In WHAT YOU BRING the voice and the music under it are one recording, every time in the cut is a time in that recording, and each talking take was made from the slice of the voice stem that begins where its shot begins.

When you make a line yourself:

- **One direction per sentence, at its start.** Write it in square brackets: who is speaking in this moment, where, and what is under the words. On ElevenLabs v4 a direction placed inside a sentence made it repeat the line up to 8 times or read the direction aloud.
- **Direct what the line costs.** A direction that says flat gets a flat reading. Say what the words cost the person who says them.
- **Two takes, each heard whole.** Keep the better reading of each line. A take much longer than a plainer reading of the same line has repeated it: on one of our films, seven of ten readings of one line did.
- **A changed word means a new line.** Make the whole line again. A word spliced into an old line keeps a trace of the word it replaced and puts two voices in one breath.
- **The last word is whole.** On another film a line cut out of a longer recording at a fixed time lost the end of its last word, and a transcript of the file read the word as whole for three versions running. A file still at speaking level in its last 50 ms is clipped.

```
si01.py build voice --line "We don't." --set direction="Quiet and certain, to one person she trusts"
```

That prints the request for ElevenLabs v4 and the checks for the result. `si01.py order voice` writes the voice orders in the form of the routed voice tool. A line listed in film.json under `"lines"`, with an id such as `l01` and the shot it is spoken in, keeps the take you choose with `si01.py pick l01 FILE`. A check of a voice file reports its length and peak, and warns when it is still sounding in its last 50 ms:

```
si01.py check voice/FILE.wav
```

## One face while a line is spoken

MiniMax H3 in reference mode moves every mouth it can see to the audio. So a talking shot shows the speaker alone, or the speaker over the listener's shoulder with the listener's back to the camera. Two faces share a frame only in moments when nobody speaks. Check the listener's mouth as closely as the speaker's.

Our prompts end the shot with a sentence that closes every other mouth. It does not always hold: in [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/) a second figure sang along in one take with that sentence in the prompt.

## The take from the line

| Model and mode | What it takes | In our films |
|---|---|---|
| MiniMax H3, reference mode | The still, the slice of the line (at most 15 seconds), a prompt | Every take of WHAT YOU BRING, and the spoken shots of ATTENTION IS ALL YOU NEED. |
| MiniMax H3 Max Lip Sync | One still and 5 to 899 seconds of audio, no prompt | [ADA LOVE](https://si01.agenc.ag/films/ada-love/) made its singing close-ups this way. It moves one still for the length of the audio with no camera move. Its sound is the audio you sent, so judge the mouth by eye. |
| A video model that writes its own sound | The still and a prompt | The first talking takes of WHAT YOU BRING came back with the speech moved in time, or silent. Every shot was made again on a lip-sync model. |

Laying a line onto a finished take did worse in our test: sync.so sync-3 could not override the mouth motion already in the take.

This prompt ran on MiniMax H3 in reference mode. Image 1 was the still, and Audio 1 was 10 seconds of the voice stem, 83.79 to 93.79 seconds into the recording. It made the take of her with the glass bird in WHAT YOU BRING.

```prompt
subject_definitions:
<Subject 1> is SI-01, a young woman with a sleek jet-black bob with blunt bangs, crimson eyes, pale skin, a navy officer's peaked cap with a gold eagle, a navy double-breasted officer's uniform with gold buttons and stars-and-stripes shoulder patches, a long open navy coat with a red lining, and polished chrome forearms and hands.
Audio 1 is the speaking voice of <Subject 1>, a calm, warm young woman's voice speaking English, reused as the complete audio track of the target video.

summary:
[reference generation + audio reuse] The target video is one continuous 2.5D anime shot that starts exactly on Image 1: the same framing, the same people in the same places, the same setting and light. Audio 1 is reused in full as the soundtrack and <Subject 1> speaks it, her lips, jaw and breathing locked to every syllable of Audio 1. Nobody else speaks.

retention_analysis:
Image 1: fully_preserved - every person, their faces, clothes and positions, the props, the setting and the light exactly as in Image 1.
<Subject 1> (appears in [Shot 1]): fully_preserved - her face exactly as in Image 1. There is only one of her.
Audio 1: fully_copy - Audio 1 is reused 1:1 as the target video's complete final audio track.

detailed_description:
Premium 2.5D anime cinematic animation exactly as in Image 1: soft painterly three-dimensional shading, glossy materials, cinematic light and colour; never photoreal, never flat cel shading.
[Shot 1] She speaks warmly to the camera, smiling, holding the small first-version glass bird in her cupped chrome hands; between phrases she looks down at it fondly, then back at the viewer; the countless glass works on the shelves around her glint. Slow push in. The camera never cuts; the framing of Image 1 is kept, with no sudden zoom or pull back. Whenever Audio 1 carries her voice, <Subject 1> (S1) speaks it, the mouth shaping every word exactly as it is heard; while Audio 1 is silent her lips stay closed. Everyone else keeps their mouths closed.

overall_soundscape:
The copied audio of Audio 1 is the only sound; nothing is added.

non_diegetic_music:
No music.
```

- **Direction between the words.** The shot says what she does between phrases: she looks down at the bird, then back at the viewer. Write the eye-line, the breath, the jaw, a small move of the head and the pauses into every talking shot, and keep them small. When a reading is flat, the face can carry what the voice does not: write what her eyes and jaw do.
- **One take for one sentence.** This take runs under three archive shots and comes back to her for the end of the sentence, so her lips never restart in the middle of it. The last line of the film works the same way, with one 11 second take.
- **The rest is the form of a sung shot.** The audio is copied whole, her lips follow it while it carries her voice and stay closed while it is silent, and every other mouth stays closed.

In a film folder, give the shot the kind `talk` in film.json and its words as its `line`. Then cut its slice. The kit cuts it from the vocal stem, else from the whole mix, from 0.2 seconds before the shot to 0.2 seconds after it on the film's frame grid. It writes where the slice starts, says where the first word falls, and warns when the slice is shorter than the 5 seconds Lip Sync needs.

```
si01.py slice s07
```

That slice comes from the film's own sound, which holds the line when it is in the song or in the recording the film was started from. A line made on its own, as a voice take, gets its slice from that take instead:

```
si01.py slice s07 --from voice/FILE.mp3
```

The slice keeps the same length and place, and the take starts on the shot's first frame, to the sample. What the command prints says where the take is heard, and warns when the line runs past the end of the shot. The talking order cuts it this way by itself once the line, listed under `"lines"`, has its take picked.

`si01.py build talk --line "..." --scene "..."` prints the MiniMax H3 reference form with her lock lines and the checks for the take. With `--model h3-lip-sync` it prints the prompt for a Lip Sync first frame instead. To make the take, write the order in the form of the routed lip-sync tool, record your yes, then send it and collect what comes back:

```
si01.py order talk --shots s07
```

```
si01.py lock orders:talk
```

```
si01.py make
```

## Check the take

```
si01.py check takes/FILE.mp4 --kind talk --shot s07
```

The check lays the take's own sound against the slice and reports the lag in milliseconds and frames, with how closely the two match. A take whose sound does not match its slice is flagged: the model may have made its own. It says on which frame of the take the shot starts. Write that frame as the shot's `enter` in film.json, and the cut plays the take from there. It draws a mouth strip, `takes/s07-mouth.jpg`: the take at the start of each word of the shot, one tile each, labelled with the word and its time. It also checks the picture as it checks any take, for frozen stretches, a choppy cadence and a jolt in the first frames.

Measure every take. On one of our films 5 of 16 MiniMax H3 takes at 2K came back with their sound moved 0.5 to 1.5 seconds later, and the lips followed the moved sound. A take is placed by its own sound, never by the time you asked for.

Then, by eye and ear:

- Play it with its own sound. Her mouth closes on the consonants and opens on the vowels.
- The words she mouths are the words of the line, in the same order.
- Every other mouth in the frame stays closed.
- Her cap stays on, and her eyes stay visible for the whole line.
- If the mouth drifts from the line, make the take again. Do not stretch it.

## Cut its sound in silence

In a kit film the song plays under every shot, and a take's own sound is dropped unless its shot has `keep_audio`: then the cut lays it over the song, with a 15 ms fade at both ends. When a talking take's own sound does go into the film, as in a dialogue edit, cut it only where it is silent.

On one of our films a talking take was entered 2.70 seconds in, to drop its first sentence. The last syllable of that sentence ran to 2.85 seconds, where the transcript had ended it at 2.62. The cut played a pop, and the start of her next words sounded cut off.

- Find the words by their level, never by a transcript's word times. On short takes those were 0.1 to 0.6 seconds off.
- Cut where the sound sits at room tone for at least 0.2 seconds, about 0.4 seconds before the first word you keep. On that film room tone sat at -50 dB.
- Fade every piece of audio you place over 15 ms at both ends. A hard edge on a sample that is not silent is a click.
- After the mix, listen to the first seconds after every cut into a talking shot. A click, or a scrap of a syllable followed by silence, means a cut fell inside a word.

ffmpeg's silence detector prints every stretch that stays under -50 dB for 0.2 seconds or longer:

```
ffmpeg -i take.mp4 -af silencedetect=noise=-50dB:d=0.2 -f null -
```

The music under a voice keeps one level: see [Sound effects and the mix](sound.md). A whole film of talking scenes is on [A film without a song](story-films.md).
