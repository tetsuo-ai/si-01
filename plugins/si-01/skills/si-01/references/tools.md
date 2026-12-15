# Your tools

The kit makes a film with whatever the person has: free web apps by paste, one API key, or their own ComfyUI. This guide covers the profile that records what they have, how the kit routes each stage to a tool, each tool's form and its known faults on her, the paste path, the agent's own tools, and keys. The whole run is in [film.md](film.md).

## Three ways to make a film

**Free web apps.** No key. For every order the kit writes a paste card. The person pastes it into the app, attaches the files it names, and saves the result in the film's `drop/` folder under the name on the card. With no key at all, `si01.py have` lists these routes, best first:

- Sheets and stills: GPT Image in ChatGPT; then Seedream 5.0 Pro in Dreamina, and Nano Banana in the Gemini app.
- Repairs: ChatGPT edits.
- Moving shots: Seedance 2.5 in Dreamina; then Gemini Omni in Google Flow, and Kling.
- Sung and talking shots: Dreamina's AI Avatar, Kling and Pika. We have measured none of them: judge every mouth by eye.
- The song: Suno.
- Voice lines and sound effects: no free app route. Suno's connector adds speech and sounds on the plans that include them.

How far the free tiers go is unpublished or unverified for most apps, and free-plan pictures are public on Ideogram and Recraft. Before the board is written, tell the person how big the film is: `si01.py plan` says how many stills and takes the board asks for and by which way, and at about 3 seconds a slot a 3-minute song is about 60 shots, so about 60 stills and 60 takes, which on free apps is 120 paste cards run by hand. `plan --length 6` makes about half as many, and `plan --kind still` makes held pictures with no takes.

Starting the film, the song map, the cut, the words and delivery need Python and ffmpeg on some computer: the person's own, or an agent's sandbox. The Claude apps can hold the skill, with her file, the builder, the films' prompts and the check, but whether their sandbox has ffmpeg is unverified (it takes files of up to 30 MB), so a film is made with an agent on the person's own computer.

**One key.** One Comfy key (`COMFY_API_KEY`) sends stills, moving shots, sung shots, voice lines and sound effects through Comfy Router, with no ComfyUI to install and no pasting. Any other one-key service works the same way for the stages it carries: ElevenLabs for voices, effects, music and word timing; fal, Replicate and OpenRouter for many models; OpenAI, Gemini, xAI, BytePlus and MiniMax for their own. A Gemini key alone has no sound effects and nothing that puts the vocal on her face. MiniMax H3 Max Lip Sync, one picture sung to a whole song, needs a fal key or the person's own ComfyUI.

**Their own ComfyUI.** As one key, but the kit posts its own graphs to the person's ComfyUI, which runs the partner nodes with their Comfy key. Partner nodes run on the providers' servers, so a ComfyUI with no GPU drives them. This way reaches the nodes Comfy Router does not list, H3 Max Lip Sync among them. Partner nodes bill the Comfy account and have no free use. One failed node stops the whole graph it is in.

The three mix: a person with a Comfy key can still paste a card into an app for one stage with `--route paste`.

## The profile

```
si01.py have
```

`have` writes `have.json` in the person's config folder: `$XDG_CONFIG_HOME/si01` or `~/.config/si01`, and `%APPDATA%\si01` on Windows. It records what was found and never a key:

- Python's version and the system;
- ffmpeg, and whether it has libx264 and AAC (the cut and delivery need them) and libass or drawtext (the words need one). On a Mac it takes Homebrew's `ffmpeg-full` first, which is keg-only and never on PATH by itself, since the plain `ffmpeg` formula has no libass and no freetype and cannot draw the words; on Windows it also finds winget's own copy, for a terminal opened before the install. Every command runs the ffmpeg `have` reports;
- the free disk space;
- each key by name, and whether it came from the environment or the system's key store;
- a ComfyUI that answers. `have --comfyui` tries only the address given, keeps it for the next run, and `none` forgets it (`--comfyui none`). Without `--comfyui` it tries `$SI01_COMFYUI`, else the address kept from last time, and no other; when nothing answers there, `have` says so and the kit sends to no ComfyUI. With none named at all, it tries the usual ports on this computer (ComfyUI's own 8188, the desktop app's 8000, then 8189 to 8199), uses the first that answers and names the others;
- on a Mac with Python from python.org, whether its root certificates are installed: until Install Certificates.command has run once, every request to a hosted model fails its certificate check, and the kit stops at the first one, sends nothing, and says where that file is;
- the agent: Claude Code, and Codex on a command in its sandbox, are found by themselves; any other agent, Grok Build among them, names itself once with `have --agent NAME`;
- the apps the person named with `--apps`. Names are kept from one run to the next.

App names the kit knows: `chatgpt`, `dreamina` (or `capcut`), `gemini`, `flow` (or `vids`), `grok`, `midjourney`, `ideogram`, `recraft`, `leonardo`, `bfl-playground`, `kling`, `pika`, `hailuo`, `runway`, `luma` and `suno`. A connector in the agent is named the same way: `suno-mcp` for Suno's connector. An app the person names moves up among the paste routes. Run `have` again after a key, an app or a ComfyUI is added: every later command reads the profile.

## How the kit routes a stage

`data/routes.json` ranks the tools for each stage (sheet, still, edit, take, sung, talk, voice, sfx, song, map, watch) on each of four paths: their own ComfyUI, a Comfy key through Comfy Router, one key, and free apps with the agent's own tools. `si01.py order STAGE` lists every way the person can make the stage and takes the first: the ranked routes that send (their own ComfyUI first, then Comfy Router, then one-key services), then other services that carry a ranked tool, then paste cards, the agent's tools and programs on this computer (apps the person named first), then alternates nobody ranked. A tool that nobody has run or measured, in any version, goes below the paste routes of tools we know.

To choose another, name it on the order:

```
si01.py order still --shots s04 --tool gpt-image-2.6
```

`--route` picks the way to it: `router`, `comfyui`, `elevenlabs`, `fal`, `replicate`, `openrouter`, `openai`, `gemini`, `xai`, `byteplus`, `minimax`, `paste`, `agent` or `local`. `data/routes.json` calls the paste path `app`, and `--route app` means the same as `--route paste`. The kit refuses a tool that does not make the stage, or a route the person cannot use, and says what is missing.

`--tool` takes the tool's id. The lines `si01.py order` prints, and every paste card, give a tool's name with its id, as in MiniMax H3 (--tool minimax-h3); the headings below give the ids too, and `data/tools.json` has every one. The lines `si01.py have` prints name the tools without their ids.

Every entry in `data/routes.json` carries `why` (the reason it ranks there) and `note` (what is unverified). `data/tools.json` holds each tool's facts: `routes` (the model id on each route), `modes`, `limits`, `measured` (what we measured, and whether on her, on our other films or in our tests), `tested` (the routes we have run ourselves), `unverified`, `billing` (as a type, never a price) and `automation` (whether its terms allow scripts). Read them before you recommend a route the person has not used.

The ranked first choices, by stage and path:

| Stage | Own ComfyUI | Comfy key | One key | Free apps and the agent |
|---|---|---|---|---|
| Sheets | Seedream 5.0 Pro, GPT Image 2.6 | Seedream 5.0 Pro, GPT Image 2.6, Seedream 5.5 | Seedream 5.0 Pro on OpenRouter, fal or Replicate; GPT Image 2.6 on OpenRouter or Replicate | ChatGPT, Dreamina, the Gemini app |
| Stills | GPT Image 2.6, Seedream 5.0 Pro | GPT Image 2.6, Seedream 5.0 Pro, Seedream 5.5 | GPT Image 2.6 on OpenRouter, Replicate or OpenAI; Seedream 5.0 Pro on OpenRouter, fal, Replicate or BytePlus | ChatGPT, Dreamina, the Gemini app |
| Repairs | GPT Image; Seedance 2.5 edit for takes | GPT Image 2.6; Seedance 2.5 edit | GPT Image on OpenAI; Seedance 2.5 edit on BytePlus | ChatGPT |
| Moving shots | Seedance 2.5 from the still; Gemini Omni; MiniMax H3 | the same three | Seedance 2.5 on BytePlus; Omni on Gemini; H3 on MiniMax | Dreamina, Google Flow, Kling |
| Sung and talking shots | H3 Max Lip Sync; H3 reference; Seedance 2.5 copy mode | H3 reference; Kling Lip Sync, untested | H3 Max Lip Sync on fal; H3 reference on MiniMax; Seedance 2.5 on BytePlus | Dreamina AI Avatar, Kling, Pika |
| Voice lines | ElevenLabs v4 | ElevenLabs v4 | ElevenLabs v4 | Suno speech, through its connector |
| Sound effects | ElevenLabs Sound Effects | ElevenLabs Sound Effects | ElevenLabs Sound Effects v3 | Suno Sounds, through its connector |
| The song | none ranked | Pika music, which the kit cannot send yet | ElevenLabs Music | Suno, by its connector or its app |
| The song map | ElevenLabs speech to text | faster-whisper and Demucs on this computer | ElevenLabs alignment and stems | Suno's alignment; faster-whisper and Demucs on this computer |

## The tools and what we know of them on her

What follows comes from `data/tools.json` and the builder's notes. "Measured" means on her unless it says otherwise. `si01.py build KIND --model FORM` writes each tool's form; `si01.py build -h` lists the forms.

### GPT Image 2.5 and 2.6 (`gpt-image-2.5`, `gpt-image-2.6`)

- Form `gpt-image`: her sheet as the first picture and an "Image 1: ..." line for each picture attached, up to 16: her sheets first, then the sheets of the other people and the place the shot names, each as the next Image N. Any width and height in multiples of 16, from 1:3 to 3:1. On ComfyUI the node returns nothing unless its custom width and height are set. `order still --size large` asks 2.6 for 3840 x 2160 at 16:9 (2160 x 3840 at 9:16), and 2.5 for 2560 x 1440, since above that 2.5's sizes are experimental.
- Ten of our twelve films drew their stills on GPT Image, at 2048 x 1152 or 3840 x 2160. In our one-take comparison on a key frame, it staged the frame best; its face likeness to her sheet was 0.49, against 0.52 for Seedream 5.0 Pro.
- Faults: it copies the face of every picture attached, so attach only her approved views. It adds onlookers to wide shots, spreads one person's costume line to everyone in the frame, and puts a salute or a patch on the wrong arm in back views. An edit redraws the whole picture a little, inside a mask as well.
- Repairs: a prompt edit first, a mask only when that fails; the mask works on the first picture only, and loosely. A masked edit closed the back of her coat on the clean cel sheet.
- Through Comfy Router, one still of her on 2.6 was the best of four (with 2.5, Seedream 5.0 Pro and 5.5): cap, eyes, both shoulder patches, one chest flag and the katana at her left side held, and the visor hid her bangs. The one on 2.5 drew two chest flags and hung the katana at chest height. One still each: make one take on her sheet before a batch.

### Seedream 5.0 Pro and 5.5 (`seedream-5-pro`, `seedream-5.5`)

- Form `seedream`: her sheet first, up to 10 pictures. The sheets of the other people and the place the shot names follow hers, each named in the prompt as its Image N, and the form's sentences that read every picture as her are written for her own pictures alone. At most 4.62 megapixels: 2848 x 1600 at 16:9 ran in our stills, and 3840 x 2160 was refused. `order still --size large` asks 5.0 Pro for 2848 x 1600 at 16:9 on the person's own ComfyUI or BytePlus, and for 2704 x 1520 through Comfy Router, which takes at most 4.19 megapixels; 5.5 through Comfy Router gets 2848 x 1600. On BytePlus set `watermark` to false.
- In our comparison, one take per model on one key frame, it drew her best: the tallest and slimmest figure, face likeness 0.52. It is our pick for sheets, because it holds a person across views. A still took 100 to 170 seconds.
- Faults: given a dressed location picture, it returned the place with her left out in 5 of 54 stills and carried the picture's props where they did not belong, so attach a cropped background. It showed a coat's lining at a closed collar 6 times, added props such as a second sword, and a second edit on an edit mottled black skies.
- Seedream 5.5 (up to 8.29 megapixels, continuous edits) ran one still of her through Comfy Router, at 2048 x 1152 in 29 seconds: her cap, eyes, bangs, both shoulder patches, chrome forearm and the katana at her left hip held, with two chest flags as on her sheet. Make one take on her sheet before a batch. No ComfyUI node for it is confirmed.

### Nano Banana 2.1 and Pro (`nano-banana-2.1`, `nano-banana-pro`)

- Form `nano-banana`: up to 14 pictures, at most 4 characters in one picture. Her sheets come first, and the sheets of the other people and the place the shot names follow, each named in the prompt as its Image N. Repairs work best over several turns of one chat, one change a turn.
- Behind on her face in our comparison: likeness 0.35 for 2.1 and 0.30 for Pro. Check her face first.
- For a first-and-last-frame take, make the last frame by editing the first frame. A last frame made from the original still sent the motion through a solid wall.

### Grok Imagine Image 2.0 (`grok-image-2`)

- Form `grok-image`: up to 5 pictures, 3 on the ComfyUI node. On an edit the picture's shape follows the first attached picture.
- On one of our other films it drew the leads 1.4 to 4.5 times too big beside crowds, in 18 of 73 shots: measure her head against the heads near her.

### Midjourney V8.2 (`midjourney-8.2`)

- Paste only: it has no API, and its terms ban automated use. Form `midjourney`: up to 4 pictures of her as edit references, an `--sref` set with `--sw 200`, and `--raw --hd --v 8.2`, which is what landed in our use.
- Its video model takes no sound, so it never makes a sung shot.

### Seedance 2.5 (`seedance-2.5`)

- Form `seedance` for a take from a still: what the first frame shows, what happens by the second, one camera move, her lines, one continuous shot. Takes run 4 to 30 seconds. The layout we used is in [The cut](manual/cut.md): SCENE CONTEXT, ACTION, CAMERA, POSITIVE LOCKS.
- First-frame mode pins the still: frame 0 is the still, then the picture springs in about 0.7 percent over frames 0 to 3, so the cut enters these takes 3 frames in. A Seedance 2.5 Draft take through ComfyUI was measured reframed by a 3.4 percent zoom from frame 0 on (one take). A reference does not pin frame 0.
- `--quality draft` on a take order makes the 480p draft: `draft: true` through Comfy Router, the Seedance 2.5 Draft model on the person's own ComfyUI. A final made from a draft kept the draft's motion and its event frames in our use, and through Comfy Router it is the only way to 1080p. `si01.py order take --final-from DRAFT` orders it: through the person's own ComfyUI (the Seedance 2.5 Draft to Final node) or Comfy Router (the draft's task id, at 1080p), the final is finished from the draft's task id, which `make` keeps with each draft take. `--quality final` alone, the default, makes a new take, at 720p through Comfy Router. The kit has not sent a final from a draft on a live route yet.
- Faults: her red irises turned into glowing eyes unless the prompt said they were natural. Prompt words get drawn or read out: "holds on her face" gave a jump cut, a camera drone appeared in frame, and sound lines were read aloud in 3 of 15 takes, so write no sound lines. Asked events landed 0.2 to 1.9 seconds off, and a first frame frozen mid-action held for 31 to 37 frames. Through Comfy, 3 to 4 jobs run at once and the rest get HTTP 429 until one finishes. It rejects uploaded references that show real human faces.
- On sung shots it sang fry and vocoded voices again in its own timing: 5 of 5 failed, twice. A clean voice on the full 1080p model held in 2 of 3 seeds. Send it a sung shot only after H3 has missed it, and check every seed.
- Edit mode is our first choice for repairing a take: it kept effects, colour, cuts, faces and mouth timing. It returns 24 fps, can drop or squeeze frames (105 for 107 in one of ours), re-framed a wide part 1.3 to 1.4 times, could not remove a glow baked into the take or stop a blink, and refused copyrighted footage. Count the frames of every edit before it goes in the cut.

### Gemini Omni Flash 1.2 (`gemini-omni-1.2`)

- Form `gemini-omni`: up to 6 pictures, 3 per character; 3 to 15 seconds; 16:9 or 9:16.
- It takes no sound: never a sung or talking shot.
- On 32 shots without talking in one of our other films it won 18 (interiors, staging, reveals, fights) and Seedance 2.5 won 11 (camera moves, fleets, close contact). It refused two killings, stayed still when a move was asked, and made cloaked figures solid.
- Its takes are tagged BT.601. The cut turns every picture into BT.709 as it lays it in.

### MiniMax H3 (`minimax-h3`)

- Form `h3-first-frame` for a slow shot with one figure: the still as the first frame and no last frame. Frame 0 matched the still closely. Ask for 2K: through Comfy Router `--quality final`, the default, asks for 2K, and `--quality draft` for 768P.
- Form `h3-reference` for a sung or talking shot: the still as Image 1 and the slice as Audio 1, up to 15 seconds of audio, never the audio alone. The layout is in [A singing shot](manual/singing-shot.md).
- Measured on our films: reference mode copied the vocal into the take and locked the mouth to it; it held on a fry vocal; 19 of 19 talking shots sat at lag 0, and 3 of them drifted partway. Regenerating a take at 2K kept the performance.
- `si01.py order take --final-from DRAFT` (or `order sung`, `order talk`) makes an approved H3 draft again at 2K from the take's own video: through Comfy Router the take goes as the base video, and on the person's own ComfyUI through H3's regenerate node. Neither has been run through the kit yet.
- Faults: a static sung shot in a cel look came back on twos until the prompt asked for animation on ones. Held notes open about 0.5 seconds late, a muted lead-in starts late, and some takes come back inside bars. A retake can come back with sound that is not the vocal, and 5 of 16 takes at 2K on another film moved their sound 0.5 to 1.5 seconds later, with the lips following it. Lay every take's sound against its slice: `si01.py check` does.
- On Comfy Router a reference take copied a 6-second vocal slice sent with the request: lag 0 ms, match 0.97, her lips open on all five words. That is one take: make one test shot before a batch. Keyframe and reference roles cannot be mixed in one request.

### MiniMax H3 Max Lip Sync (`h3-max-lip-sync`)

- Form `h3-lip-sync`: one picture and the audio, no prompt. The audio runs 5 to 899 seconds and the take is as long as the audio. The form writes the prompt for the picture; the take itself takes none. On fal, turn transcription off.
- A calm performance with no camera move. A shot that moves goes to H3 reference.
- A 30.24-second vocal gave one 2K take in 145 seconds in our tests, with the framing and the lip sync held. ADA LOVE made its singing close-ups this way.
- Its sound always matches, because the take plays back the audio it was sent: judge the mouth by eye at 8 to 10 moments. One take closed her mouth inside a soft held note until it was fed a compressed copy of the slice; on wordless parts the compressed copy made her jaw chew sideways. See [sound.md](sound.md).
- Through their own ComfyUI or fal only.

### Others

- **Runway Aleph2** (`runway-aleph2`): second to Seedance 2.5 for repairing takes. With 5 keyframes it took a whole take frame for frame.
- **sync.so sync-3** (`sync-3`): weak in our test. It could not override mouth motion already in a take and barely animated vocoded speech.
- **FLUX 3** (`flux-3`): an alternate for stills. Close on her face in our comparison, but it ignored the pose.
- **Untested by us**: Kling 4.0 (`kling-4`; its Lip Sync and Avatar modes take audio), Pika H3 Flex (`pika-h3-flex`), OmniHuman in Dreamina's AI Avatar (`omnihuman`), VEED Fabric (`veed-fabric`), HeyGen Talking Photo (`heygen-talking-photo`), LTX 2.5 (`ltx-2.5-audio`), Veo 3.1 (`veo-3.1`), Luma Ray 3.2 (`luma-ray-3.2`), Wan 3.0 (`wan-3`), Seedance 2.5 Flash (`seedance-2.5-flash`), FLUX.2 (`flux-2`), Ideogram (`ideogram-4.6`), Recraft (`recraft-4.1`) and Leonardo (`leonardo-lucid-origin`). A first take of any of them is a test: one shot, judged before a batch.
- **Ruled out**: Grok Imagine video (picture faults in our test, and it cannot take our vocal), Sora 2 (shut), Udio (no API, and downloads are disabled) and OpenAI's speech models (due to shut down on 2027-01-06).
- The song, voice and sound tools (Suno, ElevenLabs, Lyria) are in [sound.md](sound.md). A voice design, `si01.py order voice --design`, runs only on ElevenLabs v4 (`elevenlabs-v4`) through ElevenLabs, so it needs an ElevenLabs key.

## The look on the person's tools

`si01.py where` points here at the look stage. The look is the style and the outfit in `film.json`, and every still attaches the sheet that goes with its style:

| Style | What it is | Her sheets for it |
|---|---|---|
| `two-five-d` | The hello, world look: premium 2.5D anime with painterly shading. The default. | `si01-hw-look.jpg` first, `si01-hw-face.jpg` for her face and `si01-hw-sheet.jpg` |
| `clean-cel` | Line art and flat two-tone shading, after a 1990s theatrical anime feature | `si01-turnaround.jpg`: use its four standing views |
| `photographic` | A real woman on 35 mm film, generated | The same three hello, world pictures as `two-five-d` |

The outfit is `navy-dress`, her uniform, or `promo`, the same uniform cut closer and belted with glamour make-up, made for studio announcements. The promo sheet is shot from below eye level: never use it as a body sheet.

- Test the look on the tool that will make the film: frame 0 and two key frames, then one short take in motion. Ink and watercolour once won as stills and read as unfinished in motion.
- A photographic still attaches the drawn hello, world pictures too: its style's words ask for anyone drawn in them to be photographed as a real person. A drawn face reference once pulled her face toward a doll in our stills, so look at her face at full size.
- THE GOOD EARTH and ZERO, ONE were drawn to her second design, with amber eyes and one chrome arm. Take their prompts' form, never her description from them.
- `si01.py character drawn` prints every style's text; `si01.py sheets` lists her sheets.

## The paste path

When an order's route is paste, `si01.py order` also writes a card:

- `orders/cards/ID.md` for each order: the tool with its id and the app's address, the mode, every field as its own block to copy, in the app's order, the files to attach, the settings (for a take, the quality: a draft is the app's draft setting or its smallest size; for a still or sheet ordered with `--size large`, the largest size the app offers), how many takes to keep, the exact name to save the result as in `drop/`, and what to do when the app refuses.
- `orders/cards.html`: one page with every open card and a copy button for each field. It opens in any browser and needs no network.

Every paste still and sheet also says its shape in the prompt itself ("Shape: a 16:9 landscape picture, wider than it is tall."), because an app reads the prompt and can ignore a setting listed beside it. A square picture back from an app loses nearly half of itself when the cut fills a 16:9 frame: `si01.py pick` says so and gives a crop of the frame's shape to choose the part it shows, or order it again.

A card always shows its order as it is now. Every `si01.py order` and every `si01.py make`, a dry run too, writes again the card of each open paste order that changed since its card was written (a draft whose prompt was changed by hand, for one), removes the card of an order that no longer goes by paste, writes `orders/cards.html` again, and says which cards it wrote. After a hand edit, show the batch with `si01.py make --dry-run` before the lock, and the cards follow.

The person opens the page, pastes each field into the app, attaches the files the card names, and saves each result into the film's `drop/` folder as `ID.ext`, or `ID-1.ext`, `ID-2.ext` for several takes. In the studio (`si01.py studio`, [film.md](film.md)) every card has an upload box that does the saving: the person drops the app's file on it or chooses it, and it lands in `drop/` under the card's own name, after a check of its size and of what the file really is. `si01.py make` then files each one beside its order, as `stills/ID-N.png` or `takes/ID-N.mp4` with a small `ID-N.json`. Ask for the person's yes on a paste batch, and lock it, before they run the cards: it spends their own time and app allowance.

Before a card goes out, read its prompt against her file, as for every prompt; the kit has already run the word check on it. When an app refuses a prompt, its card says what to do: save nothing, tell the agent what the app said, or take the card to another app it names, with the `--route paste --tool ID` that writes the card for that app. Two refusals we know: Seedance rejects uploaded references that show real human faces, and ElevenLabs Music refuses the lyrics of existing songs.

The kit drives no web app. Midjourney's terms ban automated tools, Suno's bar robots, and ChatGPT's ban taking its output by program, so never drive those with a browser agent. For other apps, whether a browser agent is allowed is in that app's own terms, and the person decides.

## The agent's own tools

Some tools are reached through the agent, not through the kit:

- **Suno's connector** (`https://api.suno.com/mcp`, a Suno sign-in, in beta): songs, free word alignment and a beat and section map for Suno songs, stems on Pro and Premier, speech, and sounds. Tell the kit with `si01.py have --apps suno-mcp`.
- **Grok Build's /imagine**, when Grok Build is the agent. Which image model it runs is unverified. Its video tool is ruled out for her shots.
- **The Codex CLI's image tool**, when Codex is the agent. hello, world and WANTED drew their stills with it.

The kit finds Claude Code by itself, and Codex when it runs a command in its sandbox. An installed tool or a setting such as `GROK_HOME` is not taken as the agent. Any other agent names itself once with `si01.py have --agent "Grok Build"` (or its own name): its own tools are then offered, and the post text at delivery names it.

For an order on one of these, `si01.py make` prints the tool to call, the fields to give it, and where to save the result: in `drop/`, under the order id, as for a paste. Then `make` files it.

**Watching takes.** You watch. `si01.py check` writes a take strip for every take it checks, `takes/NAME-strip.jpg`: the take at 0, 25, 50 and 75 percent and its last frame, labelled, the frames the cut does not use marked. Look at her in every tile. Sung and talking takes also get their mouth strip. For a closer look, sheets of frames are quick to make, one frame every quarter second and twenty to a sheet:

```
ffmpeg -i takes/tk-s05-01-1.mp4 -vf "fps=4,scale=320:-2,tile=5x4" takes/tk-s05-01-1-sheet-%02d.jpg
```

A sheet hides motion: play the take as well.

The kit sends nothing to a watching model itself. Gemini watches video with its sound, one frame a second, through its ComfyUI node. As a judge of voice takes, its score for the same reading moved from 4 to 7 out of 10 across three calls while its descriptions stayed consistent: act on what it describes, and treat close scores as a tie.

## Keys

The kit reads a key from the environment first, then from the system's key store. It never prints one, never logs one, and never writes one into the film folder, an order or the profile. `si01.py make --dry-run` masks every key.

| Name | For |
|---|---|
| `COMFY_API_KEY` | Comfy: most hosted image, video, voice and sound models, through Comfy Router or the person's own ComfyUI |
| `ELEVENLABS_API_KEY` | ElevenLabs: voices, sound effects, music and word timing |
| `FAL_KEY` | fal: many hosted models, including H3 Max Lip Sync |
| `REPLICATE_API_TOKEN` | Replicate: many hosted models |
| `OPENROUTER_API_KEY` | OpenRouter: hosted image and video models |
| `OPENAI_API_KEY` | OpenAI: GPT Image |
| `GEMINI_API_KEY` | Google Gemini: image, video and speech models |
| `XAI_API_KEY` | xAI: Grok Imagine images, and speech |
| `ARK_API_KEY` | BytePlus ModelArk: Seedream and Seedance |
| `MINIMAX_API_KEY` | MiniMax: H3 video and lip sync |

To add one, the person runs this in their own terminal, never in a chat. The kit prints it with this script's whole path (`python3 /path/to/si01.py key set COMFY_API_KEY`, `py` on Windows), so it runs in any folder:

```
si01.py key set COMFY_API_KEY
```

It asks for the key with hidden typing and hands it to the system's store: Keychain on macOS, the Secret Service on Linux (through `secret-tool`, from the `libsecret-tools` package), the Credential Manager on Windows (untested by us). Where there is no store, the kit says so; the person then sets an environment variable of the same name in their shell profile. `si01.py key list` shows which names are set and where, never the values. `si01.py key forget NAME` removes one from the store.

- `key set` must be typed by the person in their own terminal: give them the full line the kit prints, because it refuses a pipe or an agent's shell. It never reads a key from a pipe, a file or the chat. In Git Bash's own window on Windows, they start it with `winpty`, as its line says.
- If a key is ever pasted into a chat, a file or a log, tell the person to revoke it with the provider and make a new one.
- Where the keys are made: Comfy at platform.comfy.org, fal at fal.ai/dashboard/keys, xAI at console.x.ai, and the others in the person's account with each provider. ElevenLabs has a free tier.
- Comfy Router answers HTTP 402 when the account's balance is empty. Results on hosted routes expire, so `make` downloads each one as soon as it lands: Comfy Router keeps results 24 hours, BytePlus links last 24 hours, Replicate deletes outputs after one hour.
- fal and Replicate take files by address. They accept files inside the request only when small: a few KB on fal, up to 256 KB on Replicate.
