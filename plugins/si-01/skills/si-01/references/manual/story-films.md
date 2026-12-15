# A film without a song

Make a story film with no song under it: the dialogue recorded first as its clock, one face per talking shot, action scenes built on many references, one cause per take, and the sound laid after the picture.

## The short version

- Lock the story before any picture, as for a music video.
- Record the dialogue first and edit it into one track. That track is the clock every shot is cut to.
- Show one face per talking shot, and make every talking take from its line.
- Build an action scene as one long take with many pictures attached and the action written by the second.
- Give a heavy move one cause and its result in one take. A chain of careful steps comes back light or frozen.
- Cut the picture to the dialogue first. Lay the effects after it, and the music last.
- In a fight she keeps her rules. She never strikes first.

## The same order, without the song

[THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/) was planned like a short film that happens to be sung. Critics read its treatment, and the board was rewritten around what they found. Every person and place got a sheet before the first shot was drawn. A film without a song keeps all of it: see [A whole film](whole-film.md) and [The board](board.md).

What changes is the clock. A music video is cut to its song. A film without one is cut to its dialogue edit: every line, in order, with its pauses, as one recording. [WHAT YOU BRING](https://si01.agenc.ag/films/what-you-bring/) works this way. Its voice and the music under it are one recording, and every time in the cut is a time in that recording.

Our story films are made in this order: the picture and the dialogue edit as the first version, then the sound effects, then the music.

The commands on this page are [the kit's](https://si01.agenc.ag/kit/) script: `si01.py` stands for `python3` and [the script's full path](https://si01.agenc.ag/kit/#from-a-terminal). The kit builds every film on one sound file, so start the film from the dialogue edit, with the script as its words, and run the rest from inside the film folder:

```
si01.py start "TITLE" --song dialogue.wav --lyrics script.txt
```

From there the recording is handled as a song is. `si01.py map` times its words against the script from whatever timing you have: faster-whisper when it is installed, ElevenLabs alignment with your key, or a timing file of your own. `si01.py slice` cuts each talking shot's line out of it, and the cut plays it under every shot. When music already sits under the voice, save the voice alone as `song/stems/vocals.wav` first, and the slices come from it: WHAT YOU BRING split its voice from its music with Demucs, and `si01.py stems` makes that split when Demucs is installed. With nothing under the voice there is nothing to split: skip the stem that `si01.py where` asks for first, and run `si01.py map`.

## Talking scenes

Each talking shot is made as [A talking shot](talking.md) describes. A scene adds these.

- **One face at a time.** A lip-sync model moves every mouth it can see. Frame a conversation in singles, or over the listener's shoulder with the listener's back to the camera, and put two people in one frame only while neither speaks. In the first cut of one of our story films, two faces moved to the same line.
- **A scene performed as one recording.** ElevenLabs Text to Dialogue performs a scene with timing for each line. Each line's segment carries the edges of its neighbours' words, so cut every line out in the longest silence between words. A scene of one line is plain speech. Cast each voice from the ElevenLabs Voice Library: library voices work in the API without being added to an account.
- **Two takes of each scene.** Keep the better reading of each line.
- **Cut a line by its level.** Start where the level leaves silence. End after 120 ms of steady quiet: the closure before a stop consonant is not the end of a word. Read each piece back alone, in a window that runs at least 0.6 seconds past its end.
- **Direct what it costs.** Write what each line costs the person who says it, and what the face does with it: the eye-line, the breath, the jaw, a small move of the head, the pauses, kept small. On one story cut, lines made one at a time with stock settings and tags sounded stiff.
- **Whispers under loud music.** On one film a whisper set about 1 dB under the other lines stayed clear. At 4 dB under, the whispers vanished.

When a model judges readings for you, trust its descriptions over its scores. On the same reading Gemini's score moved from 4 to 6 to 7 out of 10 across three calls, and the ranking flipped once. What it described held steady: which word carried the stress, where a word was cut off, a repeated syllable.

## Action scenes

One of our battle cuts had 118 shots. 80 were stills, each animated with one small action and one camera move, and 33 were shots taken from other films and restyled to our look. The stills read as people standing around and morphed at 480p. The restyled shots kept their own grade and anatomy, so the look jumped from shot to shot.

An action scene is now one take, built like this:

- Seedance 2.5 in reference mode, 10 to 15 seconds a scene.
- 6 to 9 pictures attached: the sheet of everyone in it, the vehicles, and a still of the place, which anchors the look. Each person is tied to their picture by its number.
- The action written second by second, with each cut inside the scene written as a hard cut.
- When the scene plays over music, a slice of the instrumental stem as the timing reference.
- No sound of its own, and 1080p for anything that will be judged.
- One look for the whole film, and no footage from other films.
- Four scenes made and watched before the batch.
- Standing, looking and breathing kept to one or two short story beats. A flashback runs 2 seconds at most.

Our music videos found the same. In [WILL I BE OKAY](https://si01.agenc.ag/films/will-i-be-okay/), flight, falling and fast montage did not survive being prompted from stills alone. Those sequences were built as grey animations in Blender and given to Seedance as a video reference, with the stills in order as image references, and ten takes in the cut were made that way. The model moved cuts toward its own pacing, by up to about 1.5 seconds, so shots were placed by what they show. In [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/) a take that could not hold its camera path got more pictures: the shot through the cracked door has four references, for the start, the middle, the end and how a glass man is made. How we block a move in 3D is on [The board](board.md).

Her rules hold in a fight ([her five rules](../character.md)). She never strikes first. She can fight and finish a fight, but only to protect someone, and she offers a hand before a fist. Her katana stays in its sheath until then.

## One cause per take

Three drafts of one heavy move, a body hauled over a rim, ran from the same first frame:

| The script asked for | The take |
|---|---|
| Drag him on his front, let go, he rolls over | He pivoted lightly onto his back by the rim, then both figures froze. |
| The same in five timed beats, the camera held wide | He snapped flat to the floor, lay still for 1.7 seconds, and rolled over with no effort. |
| One heave of his whole body throws him over the rim; he crashes onto his back and slides; the giant stands over him | It had weight, sparks, a slide and the right end pose. It is the take in the film. |

The catch before the haul went the same way. The take whose script put the drop, the lock and the slam into the wall inside one second had weight. The take with a slow haul scripted after the catch floated.

- Give a heavy body one cause and its result in a take. Never a pause followed by "then he does it himself".
- In the shot's summary, write the chain that must be seen in capital letters, and rule out the easy version, as in "never stands up".
- On that film the takes held their first frame for about 0.9 seconds, whatever the script said. Enter the cut 0.3 seconds before the first move.
- With its own sound switched on, an action take can be refused whole as a possible copyright match. When its sound will be built anyway, make it silent.
- Write the cause and its result in one beat, as the landing in [ZERO, ONE](https://si01.agenc.ag/films/zero-one/) does: see [Writing prompts for moving shots](motion.md).

A video model that reviews takes marks every departure from the script as a fault. Sort its list into what a viewer would see (floating, a snap, a freeze, a wrong arm) and what only the script knows (which hand, a missing detail), then look at those frames yourself.

## The sound after the picture

The picture and the dialogue edit are locked first. The effects come next and the music last, under the rules on [Sound effects and the mix](sound.md): every effect measured before it is placed, one flat level for the music, the loudness read and written down.

The kit's cut plays the film's one sound file, plus the own sound of any take whose shot has `keep_audio`, and its deliver lays the effects you list as cues in film.json over it. Lay the music, and any effect you pan, in an editor over the delivered master, keep the dialogue where it is, and check the file you export:

```
si01.py check film.mp4 --kind deliver
```

Frame 0 is the thumbnail here too: see [Verticals and teasers](vertical.md).
