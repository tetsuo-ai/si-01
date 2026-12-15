---
title: The tools
summary: Which tool makes each part of a film with SI-01, ranked for her on each way in: free apps, one key, a Comfy key or your own ComfyUI. How to connect each one, its limits, what we measured on her, and which routes we have not run.
---

## How to read it

Each stage of a film has a section below, from stills to watching takes. Pick the tab for the way you reach models. The tools are ranked for her, best first, and further routes to the same tools follow, marked also. Choose a tab once and every stage follows it.

- **For her** says why a tool sits where it does: what it did to her face, her figure, her uniform or her timing in our films, or what its maker says when we have not seen it. A note under it is a caveat about that route, such as a fact no source we read confirmed.
- **Run by us** says whether we have run that tool on that route ourselves. A route we have not run comes from its maker's documents and model listings. The model may be one we measured on another route, but the way in is new to us: make one small take on her sheet before a batch.
- **Every tool**, at the end, holds each tool's limits, what we measured on her and in our other films, every route to it and the sources we read.

The kit reads the same ranking. It takes the first tool you can reach, trying your own ComfyUI, then a Comfy key, then one key, then the paste cards, unless you name another.

## Connecting

You need no GPU. The cut, the words and the delivery run on your own computer with Python 3.10 or newer and ffmpeg: on a Mac, Homebrew's `ffmpeg-full`, since its plain `ffmpeg` cannot draw the words. Here `si01.py` stands for the script's full path in the kit, and every `next:` line the kit prints is the whole command, or says in words what comes first, such as installing faster-whisper; on Windows, write `py` in place of `python3`.

A key goes into your computer's own key store, typed at a hidden prompt in your own terminal: the kit never reads one from a pipe or an agent's shell. It never goes into a chat, a file or the film folder.

```
python3 ~/.claude/skills/si-01/scripts/si01.py key set COMFY_API_KEY
```

The commands here carry the script's path after the zip. After a plugin install or in a clone, put [your own path](/kit/#from-a-terminal) in its place, or ask your agent to run them.

`have` checks Python, ffmpeg, your keys by name, a ComfyUI address and the apps you use, then says what each one unlocks. The ComfyUI address you give is the only one it tries, kept for the next run; `--comfyui none` forgets it. Run it again after any change.

```
python3 ~/.claude/skills/si-01/scripts/si01.py have --comfyui ADDRESS --apps chatgpt,dreamina,suno
```

To use another tool than the first one on your way in, name it and its route:

```
python3 ~/.claude/skills/si-01/scripts/si01.py order still --tool gpt-image-2.6 --route router
```

## Nothing is ordered without your yes

Each order counts what it asks for in the service's own unit: images, seconds or characters. `si01.py lock orders:still` is your yes on a batch of stills. `si01.py make` sends only the batches you have locked and saves what comes back at once, and after `si01.py hold` it sends nothing at all. Every command of a film is on [the kit page](/kit/#making-a-film).
