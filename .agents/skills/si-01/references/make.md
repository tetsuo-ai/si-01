# Make something with her

The shortest path to a whole film of her, from your song, and to a still, a moving shot or a singing shot on its own.

## A whole film

The kit makes a music video of her with you, from your song to the delivered file. It works in the order our films did: the song, the story, the look, the board, the stills, the takes, the cut, the words and the delivery. Each stage is approved and frozen before the next one spends anything, and nothing goes to a model before you say yes to it.

1. **Install the kit** in your agent: [two lines](https://si01.agenc.ag/kit/#install) in Claude Code, Codex or Grok Build, or the skill's zip in any other agent.
2. **Give it your song** and its lyric sheet, in plain words:

   ```prompt
   Make a music video of SI-01 to my song, song.mp3, with its lyric sheet, lyrics.txt. Check this computer with `si01.py have`, use what it finds, and stop for my yes at every lock and before every batch.
   ```

3. **Say yes at each stage.** The agent writes the story and the board with you, and stops for your yes at the story, the look, the board, every batch before it is sent, the picks and the cut. Before each batch it shows you the exact requests it would send.
4. **Take your film:** the master, a 9:16 vertical, a teaser and the same teaser at 9:16, a poster and a post text draft for your viewers, ending on your own end card.

If you would rather click than type, ask the agent to open the studio, or run `si01.py studio` yourself, with the script's full path (the [kit page](https://si01.agenc.ag/kit/) says where it is). With no film yet it opens a start page: give it the song, its lyric sheet and a title, and it makes the film folder. The studio is a page on your own computer: where the film is and the next step, the story and the sung words' times to fix by ear, the look, the board with every shot's picture, the paste cards with an upload box for each, your yeses, and a player for every file the film makes. Every button runs the same command as the terminal, every yes shows what it covers first, and sending always shows the dry run first. Keys are the one thing you add in a terminal.

There are three ways to run it, and none of them needs a GPU. Each also needs Python 3.10 or newer and ffmpeg on your computer, where the cut, the sung words and the delivery run.

- **Only free apps.** You need an account in each app you use. The kit writes a paste card for every still and take: the app, what to paste, what to attach and the name to save the result under. Suno makes the song.
- **One key.** You need a Comfy key. It reaches most stages through Comfy Router, with nothing else to install. A fal key reaches H3 Max Lip Sync, which moves one picture to a whole vocal.
- **Your own ComfyUI.** You need ComfyUI and a Comfy key. Your ComfyUI runs Comfy's partner nodes, which need no GPU.

[The tools](https://si01.agenc.ag/tools/) ranks the tools for her at each stage on each of these ways, and marks the routes we have not run. Every command and what it does: [Making a film](https://si01.agenc.ag/kit/#making-a-film).

**How big a film is.** The kit cuts the board about one shot every 3 seconds, so a 3-minute song is about 60 shots: about 60 stills and 60 takes. On free apps, each of those is a paste card you run by hand, about 120 in all, and most apps do not publish how far a free tier goes. `si01.py plan` says how many stills and takes your board asks for, and by which way, before anything is made. Our own films ran at that scale and more: ADA LOVE has 74 shots in its cut, ZERO, ONE had 92 takes on its board, and NOT ABOVE YOU's second story was boarded as 51 stills. For a first film, ask for fewer, longer shots (`si01.py plan --length 6`), or a film of held stills with no takes (`--kind still`).

The page for it: [A whole film](manual/whole-film.md). The log of each film says what that order saved and where we broke it: start with [hello, world](https://si01.agenc.ag/films/hello-world/record/).

## A still

1. Build the prompt with the builder on this site's make page, or with `si01.py build still` in the kit. Or copy [her ID block](character.md) and write the scene yourself.
2. Attach one of [her sheets](character.md) as the first reference picture.
3. Run it, then check the picture against the list under the prompt. The cap, the eyes and the hands go wrong first.
4. A near miss is fixed with one edit. Give the model that picture, the sheet, and one short sentence about what to change. Do not start again from a new prompt.

The page for it: [Your first still](manual/first-still.md).

## A moving shot

1. Make the still first. It becomes the first frame.
2. Write what happens by the second, with one camera move or none. The builder's moving-shot mode, or `si01.py build shot`, lays it out.
3. Draft it small if your model has a draft size. Watch the take in motion from start to end before you judge it.
4. Make the final from the draft you approve. In the kit, `si01.py order take --quality draft` orders the draft, and `si01.py order take --final-from DRAFT` orders its final. Through Comfy Router or your own ComfyUI, a Seedance draft is finished from its task id and keeps its motion, and an H3 draft is made again at 2K; any other route makes a new take and says so.

The page for it: [Your first moving shot](manual/first-shot.md).

## A singing shot

1. Split the vocal from the song. Cut the slice that starts where the shot starts.
2. Make a still for the first frame with her face large, turned to the camera, her mouth clear.
3. Give both to a model that follows a vocal. A model that makes its own sound will sing the words to its own timing.
4. Play the take with its own sound, then lay it on the song. If the mouth drifts, make it again.

The page for it: [A singing shot](manual/singing-shot.md).

## With an agent

[Install the kit](https://si01.agenc.ag/kit/) and ask in plain words. The agent reads her file, finds prompts from the films that are close to what you want, and writes yours in the same form.

```prompt
Make a still of SI-01 at the rail of a rooftop at dawn, close-up, in the hello, world look. Show me the prompt before you run it.
```

For a whole film, give it the song:

```prompt
Make a music video of SI-01 to my song, song.mp3, with its lyric sheet, lyrics.txt. Check this computer with `si01.py have`, use what it finds, and stop for my yes at every lock and before every batch.
```

To work in your browser:

```prompt
Open my film in the studio, so I can see the board and say yes there.
```

## What you may do with the result

It is yours to share. [Using SI-01](using.md) says what we ask.
