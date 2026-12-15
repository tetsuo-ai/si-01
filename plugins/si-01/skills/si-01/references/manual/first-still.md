# Your first still

Make one on-model picture of SI-01 from her sheet and a prompt laid out our way, check it at full size, and fix a near miss with one edit.

## The short version

- Attach her reference sheet as the first image, and say in the first line of the prompt what it is.
- Write the prompt in blocks, in one order: the scene, her ID block, the sword line, the acting line, the look, the closing rules.
- Use an image model that takes reference images and follows a long prompt. We use GPT Image 2.6.
- Make two takes of the still and open both at full size.
- Check the cap, the eyes, the hands, the flag patches and the side the sword hangs on.
- Fix a near miss by giving the model that exact image and one short instruction. One edit from the good image, never an edit of an edit.
- A fault that returns in every take is in a reference image. Change the reference.

## What to attach

Her [reference sheet](../character.md) goes in as Image 1. Use the sheet drawn in the look of your film. The [builder](../make.md) attaches three pictures of her for the hello, world look (the look, her face and her sheet) and one for the clean cel look, and opens the prompt with a line for each that says what to take from it. In [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/) every still with her in it took that one image.

The model follows the picture over the words. On [hello, world](https://si01.agenc.ag/films/hello-world/) the first sheet showed her sword and drew the chest patches with a diagonal cross. The sword came back in shots written without it, and the patch came out as a different flag. We replaced the sheet with one that has no sword and upright patches. The sword stopped coming back. The patch still came out wrong in one later still, which is why the chest flag is in the check table below.

Add a reference only for a reason:

- A still of the place, for every shot set there. Without it the model invents the room.
- A style frame, for shots she is not in. Without it they drift toward photographs.
- An image of her face alone. [ADA LOVE](https://si01.agenc.ag/films/ada-love/) and [ZERO, ONE](https://si01.agenc.ag/films/zero-one/) passed one beside her sheet.

## How the prompt is laid out

This is the prompt for still S32 of CAN MACHINES THINK, the close-up at 3:21 of the film, as it ran. It has 582 words in fifteen paragraphs. Seven are shown, in their order.

The reference line:

```prompt
Image 1: the SI-01 character sheet: her face, hair, officer's cap, uniform and chrome body.
```

The scene: the camera, where she is, what she does, the light.

```prompt
Close-up at eye level: SI-01 holds the sealed paper in her chrome hand and looks up toward the darkness it fell from, her jaw set, her crimson eyes hard with quiet anger, not crying. The red wax seal catches the light; the writing on the paper is unreadable. Behind her, the dark panes of the glass room. Shallow depth of field.
```

Her block, in three paragraphs: face, cap, uniform. This is the first. Paste the whole [ID block](../character.md) here.

```prompt
SI-01 (keep her EXACTLY as in the SI-01 character sheet: the same face, hair, proportions and uniform): a slim adult woman in her mid-twenties of average height, a calm, kind, grown-up face, pale skin with a faint dusting of freckles, a sharp glossy jet-black bob cut at the jaw with straight blunt bangs, deep crimson-red eyes with natural highlights (never glowing).
```

The sword line:

```prompt
Her katana hangs sheathed at her LEFT hip: a Japanese katana with a long red-wrapped grip, a small round gold guard and a long black lacquered scabbard; never a Western crossguard. Exactly one sword, always sheathed.
```

The acting line:

```prompt
SI-01 is still, natural and sincere: a calm closed-mouth expression, no head tilt, no smirk, no glamour or pin-up posing, no tears.
```

The look, one block that is the same in every still of the film:

```prompt
Art style: premium 2.5D anime cinematic: anime faces and proportions rendered with soft painterly three-dimensional shading and glossy realistic materials, like a high-end anime game cinematic trailer. Cinematic lighting, atmospheric haze, depth of field, rich fine detail, crisp focus on the subject. Never flat cel shading, never photorealistic, never cartoonish. Every figure is drawn in this same style. The stained glass is real glass: thick hand-blown panes with bubbles and streaks, black lead lines, light passing through it.
```

The closing rules, shown without the words about hands that this prompt ran with:

```prompt
Correct anatomy: two arms. No text, no letters, no numbers, no logos, no signs, no watermark.
```

The other eight paragraphs are her cap, her uniform and this film's own lines: two camera rules for her, a line that keeps other people out, the palette, a line asking for one bold idea, and a rule against water. More are on [its prompts page](https://si01.agenc.ag/films/can-machines-think/prompts/).

### What each block is for

Her block is pasted, never retyped or shortened. A rule that lives in the shared block cannot be left out of a prompt. [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/) put the cap rule there after its opening had to be rebuilt.

The sword line says where the sword is in this shot, and a shot where she carries none says that. When a shot moves the sword, rewrite the line. In [WILL I BE OKAY](https://si01.agenc.ag/films/will-i-be-okay/) a prompt put the sword on a bench while her block still hung it at her hip. The model drew both and bent the sword in two.

The acting line holds what she never does: the head tilt, the smirk, the posing, the tears. What she feels in this shot belongs in the scene, as in "her jaw set, her crimson eyes hard with quiet anger" above.

## The model we use, and what to ask of any other

We make stills on GPT Image 2.6 (on GPT Image 2.5 before December 2026). Our first two films, hello, world and WANTED, used the image tool inside the Codex CLI. CAN MACHINES THINK made every still at 3840x2160. ADA LOVE and ZERO, ONE made frames at 2048x1152 at the top quality setting.

Any other model has to take reference images with the text, follow a prompt of several hundred words, and edit an image you give it by changing one thing and keeping the rest. ZERO, ONE passed four images to its first still: her face, her outfit sheet, an object sheet and a painting of the place.

## What to check before you keep it

Open the still at full size. A small view hides these faults.

| Check | On model | How it goes wrong |
|---|---|---|
| Cap | On her head: navy, glossy black visor, gold cord, gold eagle. | Missing, or in her hand. A portrait, window or statue of her inside the picture needs the cap too. |
| Eyes | Crimson, normal human eyes, lit under the visor. | Glowing, or lost in the visor's shadow. |
| Hands | Two chrome hands with one thumb and four fingers each, each on an arm that starts at a shoulder. | A third arm half hidden by the coat. A palm that faces the wrong way. A thumb on the wrong side. |
| Flag patches | Stars and stripes on both shoulders. The chest flag upright, star field at the top left. | A diagonal cross where the flag should be. |
| Sword | One katana at her left hip: the right side of the picture when she faces you, the left side from behind. Red-wrapped hilt, small gold guard, black scabbard, one straight line. | On the other hip, bent, or drawn twice. |

Do not pass a hand because it looks natural. Name which hand it is from its arm, name which way the palm faces, and work out which side the thumb must be on. Trace each arm from the shoulder and count the arms. In WILL I BE OKAY one still was shown with a third chrome arm rising from her waist. It had passed a look at the whole frame.

Check the other people's hands too, then look at the whole picture small. Everything that breaks her is listed under [out of uniform](../character.md).

## Fix a near miss with one edit

When a still is right except for one thing, a new prompt changes everything else. Give the model the still itself and one instruction. This edit ran on still S06 of CAN MACHINES THINK, where her reflection in a window faced the wrong way:

```prompt
Image 1: a still from the music video: a woman in a navy officer cap in profile looking at the painted glass face of a boy in a church window, with her faint reflection on the glass.

Fix the reflection in Image 1. Her faint reflection on the window glass faces the wrong way: the glass faces the camera, so her reflection must face the same way she does, to the right. Keep everything else in the image exactly the same: her, her pose and her gaze, the boy in the stained glass, the window, the light and the colours.
```

It ran four times, and the second result is the still in the film. The instruction names the one change, gives the reason in the picture's own terms, and lists what stays.

- Edit from the good image. An edit of an edit is softer with each pass.
- An edit redraws the whole picture. Run every check again afterwards.
- When a hand fails one edit, change the picture. ADA LOVE restaged two stills so the hands were out of frame.
- A reference that asks the model to keep an earlier version also keeps that version's face.

An approved still is the first frame of [your first moving shot](first-shot.md).
