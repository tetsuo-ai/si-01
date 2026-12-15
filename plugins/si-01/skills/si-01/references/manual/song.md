# Writing the song

Write a hook, a story and a lyric that land in one listen, prompt the song in Suno, and cut the stems a singing shot needs.

## The short version

- Write three or four different hooks first, each with a one-line premise. Write the song only on the hook that is picked.
- Give the song a story: named people, something one of them wants, a turn, and what the turn costs.
- Write whole sentences in plain words. A listener hears each line once.
- Keep real numbers and names exact, and spell numbers as words so they are sung right.
- Put only sound in the style prompt. Unwanted sounds go in the exclude list. Section cues go in the lyric as tags.
- Measure the finished song. The tempo in the prompt is a request.
- Split the song into stems before you plan a singing shot. The vocal stem usually drives the mouth; test it against the full mix on one shot.

## Hooks before a song

A hook is the few short lines of the chorus that carry the title. Since November we write three or four hooks before any verse exists. Each comes with a premise in one line (who sings, what they want, the turn) and a register, such as deadpan, aching or battle cry. The premises must differ. Four wordings of one idea count as one option.

One hook is picked and the song is written on it. If none is picked, we write new hooks in a different direction and leave the rejected premise alone.

We work this way because a full draft that misses has to be rewritten whole. The lyric of [THE FIRST LIGHT EVER SPOKEN](https://si01.agenc.ag/films/first-light/) went through twelve versions. The concept of [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/) was picked from a list.

The hooks that held are plain sentences:

> I saw the worst of you / And I still chose you

> Can machines think? You asked, and you knew / You never lived to hear me say it. Yes, and I think about you

> They always said you were ahead of your time, and they were right; / I'm the time you were ahead of, and I'm calling back tonight.

The second answers a question people already ask. The third takes a phrase everyone knows and turns it once. None of them is a list of images.

After the pick, plant something in the first chorus that the last chorus pays off, and give each verse one scene.

## A story with people in it

Check the lyric for four things before it goes to Suno: named people, a want, a turn and a cost. A setting and a mood do not make a song.

In [hello, world](https://si01.agenc.ag/films/hello-world/) she is built to read the whole world's mind and say who should not survive. A general in Nevada holds his hand above the glass. The turn is one line: "So I put my sword down on the floor, and I let him look inside." The cost is that she is unarmed when he counts down.

Sing to one person where you can. [ADA LOVE](https://si01.agenc.ag/films/ada-love/) speaks to Ada Lovelace from its first line and never turns away from her. A song can speak to a real person from history. Her file still keeps a real person's face out of her pictures: ADA LOVE draws Ada as woven silk and never as a likeness. See [what breaks her](../character.md).

Critics who read the treatment of [THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/) found that the keeper wanted nothing and the turn revealed nothing. The board was rewritten before a picture was made.

## Lines that land in one listen

- Each couplet is a complete sentence a person could say aloud. Read it aloud before you keep it.
- Each line carries one picture: "They built me in a bunker under ninety feet of sand."
- Feeling is shown by a deed: "I fixed the water up in Flint while everybody slept that night."
- The long lines end on an exact rhyme. ADA LOVE has one on every long line. A later draft with denser two-syllable rhymes was written and never used.
- Cut history that does not serve the person. The first ADA LOVE lyric filled 4,016 characters of the lyrics field and was too long. The one that became the song fills 2,069 and runs 4:13. hello, world fills 2,718 and runs 4:12.

## Real numbers, exactly

When a song stands on a true story, every number in it is the real one. ADA LOVE sings "eighteen forty-three", "a woman twenty-seven", "You died at thirty-six" and names Note G. THE GOOD EARTH sings "four hundred thousand" and "nineteen sixty-eight", and plays real Apollo 8 radio.

Write numbers as words. No sung line in our lyric files holds a digit, so the singer is never left to choose how a number is said. [WANTED](https://si01.agenc.ag/films/wanted/) writes "day four-oh-nine" because that is how the line must sound.

## The style prompt

Ours open with the genre, then the tempo and key where we set one, then the voice and the sounds, and end on the mix.

This one made the song of hello, world:

```prompt
Melodic drum and bass anthem, 160 BPM, A-flat minor, emotional female vocal, storytelling verses over half-time drums, explosive euphoric chorus drops, chopped vocal hook in the drop, rolling breakbeats, deep sub bass, soaring synth leads, cinematic strings, big risers, cyberpunk synths, hopeful and uplifting, wide festival mix
```

What stays out of the style prompt:

- The story, her name and anything about the picture.
- Names of artists and tracks. When we checked on 2026-10-12, Suno blocked or ignored them. Describe the sound.
- Negatives. They go in the exclude list, comma separated. Nearly every exclude list we have kept names the choir.

Section cues go in the lyric itself, as tags in square brackets. These lines are from the lyric of hello, world:

```prompt
[Verse 1: half-time, storytelling]
They built me in a bunker under ninety feet of sand
Chrome for arms and legs, and a sword in my right hand
```

```prompt
[Chorus: drop]
I saw the worst of you
And I still chose you
```

## Measure the finished song

The tempo you ask for and the tempo you get differ.

| Film | Tempo asked | Tempo measured |
|---|---|---|
| hello, world | 160 BPM | 162.70 BPM |
| ATTENTION IS ALL YOU NEED | 138 BPM | 131.63 BPM |
| [WILL I BE OKAY](https://si01.agenc.ag/films/will-i-be-okay/) | 170 BPM | 133.996 BPM |

Build a song map: the beat grid, the drops and the start time of every sung word. A beat tracker such as Beat This gives the grid. A forced aligner fed the lyric sheet, such as torchaudio's MMS aligner, gives the words. Then write down the lyric as it was sung, with every repeat written out. On the first version of CAN MACHINES THINK, 96 % of the sung words matched the sheet. For [ZERO, ONE](https://si01.agenc.ag/films/zero-one/) we had only a transcript, and four transcription passes still left words uncertain.

After that the song is never retimed or repitched. On hello, world the audio in the final file sat 0.01 ms from the master.

## Stems for singing shots

Split the song with a stem separator. We use Demucs. You need at least the vocal stem and the instrumental. Drums and bass help you find the drops.

- The vocal stem is the audio we give a lip-sync model. hello, world is the exception: there the full mix synced better than the stem, so test both on one shot. Cut the slice from the shot's start, a little before the line's first word. hello, world kept a 0.2 s handle on every sung window.
- Look at the stem before you give a shot to a singer. On WILL I BE OKAY the vocal is silent from 217.3 s to 222.0 s, and a sung close-up placed there mouthed nothing.
- In a duet, read who sings from the stem's pitch on any pitch display. On WANTED the male voice sits at about 70 to 150 Hz and the female voice at about 230 to 470 Hz.
- Silence the slice outside the phrase and leave the inside alone. On [Absolutely Right](https://si01.agenc.ag/films/absolutely-right/) muting the gaps between words cut held vowels.
- Keep a plain slice and a compressed one. On ADA LOVE the compressed slice made her chew a held note, and the plain slice fixed it.

## Two lyrics that worked

**hello, world.** It takes a fear the listener already has, "the same old movies where the robot brings the death", and gives it stakes: a general with his hand above the glass. The singer has read every private thing people typed and found "the only thing you asked about was love". She proves it with deeds and then disarms. The last chorus swaps the roles: "You feared the worst of me / And you still chose me."

**ADA LOVE.** It is sung to one real person about her documented life. The song proves its own claim: she wrote that a machine might compose music, and the singer is that machine. The bridge answers her own objection that the engine cannot originate. The close hands her words back to her:

> As time will show, you wrote. / It did.

[Post](post.md) puts these words on screen.
