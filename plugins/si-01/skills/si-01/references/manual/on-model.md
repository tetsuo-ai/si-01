# Keeping her on model

Hold her face, cap, uniform and sword steady from still to still with one ID block, the right sheet, single edits and a list of what drifts.

## The short version

- Paste one ID block into every prompt, in the same words. Keep a long form for close shots and a short form for wide ones.
- Make the sheets before any scene and attach a sheet to every still. A still drawn from words alone drifts.
- The image model copies the picture before it reads the words. When a detail keeps coming back wrong, it is in a reference. Change the reference.
- Build anything attached or carried as an object first, then draw it worn, one view per image.
- Fix a nearly right image with one edit of that exact image. Do not start again and do not stack edits.
- Mark a wrong reference the moment you find it, so it cannot be attached again.
- In a back view her sword is on the left of the picture and her coat is closed. Check both on every turnaround.

## One ID block, the same words every time

Her ID block is her description as prompt text. The current one is on the [character page](../character.md). On each film we write it once, in one file, and build every prompt from that file.

We keep two lengths. The long form goes on stills where she is large in the frame. The short form goes on wide shots and on prompts that already carry a set and a second person. These two ran on [THE FIRST LIGHT EVER SPOKEN](https://si01.agenc.ag/films/first-light/).

```prompt
SI-01 is the woman of her character sheet exactly: a slim adult white woman of about twenty-five, a refined oval face, almond-shaped deep crimson eyes with dark upper lash lines (natural, never glowing), a very faint dusting of freckles across her nose and cheeks, a sleek straight jet-black bob to her jaw with blunt bangs at her eyebrows; her navy officer's peaked cap with the gold eagle badge and gold braided cord ON HER HEAD; a navy double-breasted officer's jacket with gold buttons and stars-and-stripes shoulder patches; a long navy coat-tail lined in crimson that opens at the FRONT only and hangs closed at the back; polished chrome forearms and hands, chrome lower legs and black heels; ONE full-length katana (red-wrapped hilt, one gold guard, black lacquered scabbard running from her LEFT hip down past her knee) sheathed at her LEFT hip.
```

```prompt
SI-01 (her character sheet): black bob with blunt bangs, crimson eyes, her navy officer's peaked cap with the gold eagle ON HER HEAD, navy officer's uniform with stars-and-stripes shoulder patches and a long navy coat-tail lined in crimson, chrome forearms and hands, ONE red-hilted katana in a black scabbard sheathed at her LEFT hip.
```

These are quoted to show the two lengths, the long one without the count of fingers it ran with; paste the current blocks from the [character page](../character.md), which keep the katana as its own line. Both name the same marks in the same words, and the short form adds nothing new. The words in capitals are the ones we had to fix on earlier films: the cap, the one sword, the left hip, the back of the coat.

When a shot changes one of her fixed items, swap the line for that shot. On [WILL I BE OKAY](https://si01.agenc.ag/films/will-i-be-okay/) a still asked for her sword lying on a bench while her ID block still said it was sheathed at her hip. The model tried to do both and drew a sword with a kink in it. [hello, world](https://si01.agenc.ag/films/hello-world/) used this line in every shot where she does not carry the sword:

```prompt
She has no katana: no sword, no scabbard, no red-wrapped hilt and no sword belt anywhere on her body; her left hip shows only the plain navy jacket hem and the open navy coat.
```

What is [regulation](../character.md) for her holds for every picture of her inside the world. In [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/) the statue and the stained-glass window of her wear the cap.

## Sheets before scenes

For a new character the order is: a description with exact marks, face candidates and one pick, sheets on plain grey, then scenes. For her the first three are done. Use the [reference sheets](../character.md) and do not run a new round of faces: separate generations come out as different people.

Every other person and place in your film needs a sheet too. The first cut of [THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/) had people changing from scene to scene. The delivered film began with sheets for 8 people and 9 places, and every still was drawn from them.

This is the first paragraph of the first sheet prompt on hello, world:

```prompt
Character reference sheet on a plain mid-grey studio background, 16:9 landscape. Four views of the SAME woman side by side, same exact outfit in every view, neutral standing pose, arms relaxed: (1) front full body, (2) three-quarter full body, (3) back full body, (4) a large head-and-shoulders close-up of her face. Her sheathed katana hangs at her left hip in the three full-body views. Even soft studio light, no shadows on the background.
```

That sheet showed the sword, and its chest patches came out as a wrong flag. The sword then came back in shots that asked for none, and the wrong patch was copied. We made a second sheet with no sword and upright patches, and that one became the lock.

Render sheets at the largest size the model gives. [Absolutely Right](https://si01.agenc.ag/films/absolutely-right/) drew its sheets at 3840x2160, and so have our films since WILL I BE OKAY. Render wide shots large as well: an upscaler invents a face when it is about 15 pixels tall.

## Which sheet for which job

| Job | Attach | Seen on |
|---|---|---|
| A still in the 2.5D look | A frame in the look, her face in close-up, then her sheet | [ADA LOVE](https://si01.agenc.ag/films/ada-love/) |
| A still in the clean cel look | A style reference, then the clean cel sheet: four views and a head, sword on | WILL I BE OKAY |
| A photographic still | Her photographic face and a photographic turnaround | Absolutely Right |
| A shot with an attached part | The object sheet and the wearing view at the shot's angle | An early board of ours |

For the style reference, use any clean cel still from the [WILL I BE OKAY](https://si01.agenc.ag/films/will-i-be-okay/) or [THE FIRST LIGHT EVER SPOKEN](https://si01.agenc.ag/films/first-light/) page, and tell the model to take its technique only.

Do not pass a drawn sheet as the face reference for a photographic still. In our stills it pulled her face toward a doll.

Say which sheet you mean by film. THE GOOD EARTH and [ZERO, ONE](https://si01.agenc.ag/films/zero-one/) were drawn from a different sheet of her, with amber eyes and one chrome arm. Stills from the two sheets do not mix.

## Attached and carried things: the object first, then worn

We learned this on a character with an attached part. The approved art had the wings fixed to the shoulders, and every reference made from it copied that, whatever the prompt said. This order worked:

1. An object sheet. The part alone on grey, from every angle. For a symmetric part, draw one side and mirror the paired views so no two views disagree.
2. Wearing views. The character wearing the part, one view per image, drawn from a reference without the part. Each prompt says what is in front of what.
3. Every scene takes the object sheet, the wearing view that matches the shot's angle, and the ID block.
4. Check every view at full size: where the part attaches, and that the views agree as a solid object.

Three scene stills then came back right on the first take.

She has no wings ([what breaks her](../character.md)). On her the carried part is the katana. hello, world kept the sword off her sheet and attached a sword reference only to the shots where she carries it.

## Fix by one edit from a good image

- When an image is nearly right, give the model that exact image and one short instruction. A fresh prompt changes things you had approved.
- Avoid edits on edits. Each pass softens the picture. If a second fault shows, go back to the good image or generate again.
- Try a plain prompt edit first. Use a mask only when that has failed, or for one small area.
- An edit redraws the whole picture a little. Check all of it again.
- After one failed fix of a hand, change the composition. On THE FIRST LIGHT EVER SPOKEN five redraws of one hand lost to a new shot with no hands in it.

This edit closed the back of her coat on the clean cel sheet. It ran on GPT Image 2.5 with a mask over that one area, and THE FIRST LIGHT EVER SPOKEN was drawn from the result.

```prompt
Image 1: the character sheet to edit.

Edit only the masked area, which is the lower back of the fourth full-body figure (the back view). Her long dark navy coat-tail is fully CLOSED at the back from the waist down to the hem: one smooth, unbroken navy panel with a single straight centre seam. No vent, no slit, no split, no opening of any kind, and nothing visible beneath it: no skirt, no stockings, no legs and no red lining showing through. The hem is straight and level just above her ankles; below the hem only her chrome ankles and black high heels show, standing as before. Same dark navy wool, same thin red edge at the hem, same lighting, shading and 2.5D anime cinematic style as the rest of the sheet. Everything outside the mask stays exactly as it is.
```

## Marking a bad reference

When a reference turns out to show something wrong, mark it at once, with the reason and the file to use instead. Move the file out of your reference folder and put the fault in its name. In a kit film folder it goes into `set-aside/`. THE GOOD EARTH keeps its wrong stills as `V1C1.arm_backwards.png` and `P7.no_mouth.png`. Check the approved art too: a wrong source spoils every image made from it.

## Turnaround traps

**The sword's side mirrors.** It hangs at her left hip. Facing us, that is the right side of the picture. From behind, it is the left. These lines ran on NOT ABOVE YOU and [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/):

```prompt
Her katana hangs sheathed at her LEFT hip (the right side of the picture when she faces us): a red-wrapped hilt, a small gold guard and a black lacquered scabbard. Exactly one sword, always sheathed.
```

```prompt
Seen from behind, her long navy coat-tail hangs closed down her back to her ankles and covers the backs of her legs. From behind, her katana is on the LEFT side of the picture.
```

Arms mirror too. The salute that ends THE GOOD EARTH is seen from behind, and it came back on the wrong arm twice. We mirrored the picture, then made one edit for the sleeve patch the mirror had moved.

**The coat is closed at the back.** The back view on the hello, world sheet has an open centre vent, and the sheets drawn from it copied the vent. The clean cel sheet was fixed with the edit above, and the long ID block now says where the coat opens and where it hangs closed.

## What drifts first

These are the parts we have had to fix. Look at them first, at full size.

| Part | How it went off model | Film | What held it |
|---|---|---|---|
| Chest flag | Drawn with a diagonal cross | hello, world | A corrected sheet and a stripe-by-stripe line |
| Sword | Back in a no-sword shot, kinked, on the wrong hip, a new size each shot | hello, world, WILL I BE OKAY | A sheet without it, one sword line per shot, its length in words |
| Cap | Off, or in her hand | NOT ABOVE YOU | A cap line in every prompt |
| Eyes | Glowing, in the still or once it moves | NOT ABOVE YOU, Absolutely Right | "never glowing" in the ID block, the irises checked at full size on the still, and an eyes clause in every video prompt |
| Coat | An open vent in back views | hello, world | The closed sheet |
| Hands and arms | A third arm, a backwards hand, a thumb on the wrong side | WILL I BE OKAY, ADA LOVE | Hands staged out of frame or in profile |
| Pose | A head tilt, a smirk, a hand reaching at the lens | NOT ABOVE YOU | An acting line in every frame she is in |

Next: [Writing prompts for stills](stills.md) and [Checks before anything ships](checks.md).
