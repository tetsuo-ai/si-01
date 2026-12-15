# Writing prompts for stills

Write a still prompt the way our films do: reference lines, the shot, her ID block, the set, the look and the rules, model by model.

## The short version

- Build the prompt from blocks kept in one file, in this order: reference lines, the shot, her ID block, the set, the look, the rules.
- Give every reference image a line that says what to take from it and what to ignore.
- Write the shot as a camera, her place in the frame, what she does and the light. Give measures.
- One lyric line, one picture. Check that the picture does what the line says.
- For the first frame of a singing shot, make her face large, turned to the camera and clear of hands.
- Keep words out of stills and draw them later.
- Check every still before a take is made from it: [Checks before anything ships](checks.md).

## The anatomy of a still prompt

Three stills from three films, as they ran. Each quote is the top of its prompt, and the blocks that followed are named under it.

The first verse sung frame of [hello, world](https://si01.agenc.ag/films/hello-world/), in the vault:

```prompt
Scene: Medium close-up from the chest up, camera slightly low: her shoulders are turned a slight three-quarter toward camera-right with her face to the lens, framed off-centre with her face on the left third of the frame. She stands on the dark polished floor of the colossal round vault of the attached images, right below the long curved observation window, which glows high behind her on the right with the small figures of scientists in white coats and the grey-haired general in his olive uniform looking down at her. Nothing is attached to her; the loose black cables hang from the ceiling far behind her, out of focus. Rings of white strip light on the ceiling, curved dark-glass walls with faint scrolling lines of light, cold steel-blue top light, a thin red warning-lamp rim light along one side of her face, haze.
```

After it came her ID block, a line saying she carries no sword in this shot, the singing-frame block, the look and the rules.

Frame 0 of [THE FIRST LIGHT EVER SPOKEN](https://si01.agenc.ag/films/first-light/), on GPT Image 2.5 at 3840x2160:

```prompt
Image 1: the style reference: its drawing and painting technique only (line art, two-tone cel shading, how chrome, cloth, hair and faces are drawn, the painted light, glow and sky, the palette handling); none of its people, props, setting or composition.
Image 2: SI-01's character sheet, drawn in the locked look: her face, black bob with blunt bangs, crimson eyes, faint freckles, navy officer's cap with the gold eagle, navy uniform with stars-and-stripes shoulder patches and the crimson-lined coat-tail, chrome forearms, hands and lower legs, the red-hilted katana in its black scabbard; her coat-tail is open at the FRONT only and is one closed navy panel at the back; take the character's design exactly, not the sheet's layout, grey backdrop or multiple views.

Hook frame. Medium-wide shot at eye level on the narrow steel catwalk that rings the rim of the old white radio dish at night: SI-01 stands alone at the railing, three-quarter to the camera, her face turned to look straight into the lens, her chrome hands resting on the rail. Behind and above her the Milky Way arcs across the whole sky in a dense river of stars; below her the great white bowl of the dish curves away, pale in the starlight; far below, the small control cabin's one warm window. Cool blue-white starlight rims her cap and shoulders; the warm window light catches the gold eagle. She is calm and still, mouth closed. Her navy officer's cap stays ON her head. Her ONE katana stays sheathed at her LEFT hip: red hilt, one gold guard, one straight black scabbard.
```

Four blocks followed: her short ID block, the dish as a set, the look and the standing rules.

The still behind frame 0 of [ADA LOVE](https://si01.agenc.ag/films/ada-love/), on GPT Image 2.5 at 2048x1152:

```prompt
Image 1: a real frame from our film: the woven-silk world of 1843 (match its weave, palette, light and rendering; ignore its composition).
Image 2: SI-01's face in close-up: her exact face, eyes, bangs and cap (ignore her open smile, the wet lashes and the daylight background).
Image 3: SI-01's character sheet: her uniform, the long coat-tail with its crimson lining, the stars-and-stripes shoulder boards, her chrome arms and legs.

Frame: the opening frame of the film. A close-up of SI-01 from the chest up, slightly left of centre, the camera at her eye level. She is singing softly, lips parted on a word, her red eyes fixed with longing on something just to the right of the camera; warm amber candlelight and gold glints fall across her face, cap and collar from the right, from a glowing tapestry out of frame; behind her the vast dark archive: colossal dark tapestries hanging in rows into shadow, gold threads catching the light; a few loose gold threads drift in the air between her and the lens.
```

Thirteen blocks followed, among them the look, the set, her ID block, an arms block and a no-text block.

What the three share:

- The camera comes first: the shot size and the camera's height.
- Her place in the frame is stated: the left third, slightly left of centre, at the railing.
- What the shot puts at risk is said again inside it: the cap on, the sword at her left hip.
- What must be absent is named: "Nothing is attached to her".

Her ID block is on [Keeping her on model](on-model.md). More prompts: [hello, world's prompts page](https://si01.agenc.ag/films/hello-world/prompts/).

## Composing for the lyric and the cut

- **One line, one picture.** The first ending of THE FIRST LIGHT EVER SPOKEN was six loosely related images. We replaced them with six that each show their lyric.
- **The picture does what the line says.** In [THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/) a thumb must hide the Earth on "hid the world from view". One still had a thumb narrower than the Earth. We measured both widths in pixels and asked for an Earth half as wide as the thumb.
- **Give the measure.** A long list of composition wishes gets the nearest usual picture. We wrote this sentence for THE GOOD EARTH after a request for clear space above her head still put her cap at the top edge:

```prompt
SI-01 stands in the exact centre facing the lens, small enough that there is clear space above her: the top of her cap is a quarter of the way down from the top edge, and she is cut just above the knees by the gold Dial, whose near rim is a soft gold bar along the bottom edge.
```

- **Frame 0 is the thumbnail.** Build it as one complete frame with the hook in it, and never fade in from black.
- **A montage cut on the beat is not a story.** The first board of ADA LOVE was 104 such panels. We rebuilt it section by section, with singing holds of 6 to 10 seconds.
- **Hold her size across a cut.** In [WILL I BE OKAY](https://si01.agenc.ag/films/will-i-be-okay/) a still drew a far figure large, and the take shrank the figure as the camera arrived. Draw a far figure as a speck.

## References and what each one is for

The model follows the picture over the words, so each picture gets a job. These lines opened the still of her at the gold Dial in THE GOOD EARTH. That film drew her from a different sheet, with amber eyes and one chrome arm.

```prompt
Image 1: SI-01's face, cap, collar and flag shoulder boards: draw her face exactly like this, and match this drawing style exactly.
Image 2: SI-01's whole design from the front: the uniform, the chrome right arm, the natural left arm with a navy wristwatch, the slim trousers and the heeled boots.
Image 3: THE PLACE: how the Record looks from the Dial. It is two kilometres tall and close, so it is a WALL of engraved gold that fills the whole background and runs off every edge of the frame; only part of its black circle shows. Draw the gold, its ring bands, its engraving, the Dial, the pale dust and the hard light like this, from this shot's own camera position. Never draw the Record as a whole round disc that fits inside the picture. The woman in this painting is SI-01; ignore her pose.
```

- **The face** gets an image of its own, ahead of the sheet, when her face is large in the shot.
- **The sheet** carries the uniform. Tell the model to take the design, "not the sheet's layout, grey backdrop or multiple views".
- **A style reference** is for technique only. Say so, as the first line of THE FIRST LIGHT EVER SPOKEN's prompt does. Even so, a character from an earlier film leaked in from it once.
- **A set reference** stops the model inventing the room. Draw a recurring set once, write its sizes in metres, and attach that picture to every later shot of it.
- **A picture of the right thing** fixes a prop that rewording does not. On THE GOOD EARTH each such fix took one edit with that picture as the second image.
- **An earlier version** of the same still keeps the old face. Drop it when the face is the fault.

## Cropping a reference to her alone

One hello, world frame of her has the general beside her, and her face close-up has people behind it. ADA LOVE passed the close-up whole and wrote what to ignore into its line. Since then we crop both frames to her alone before passing them, because the model may copy the extra people.

The same holds for places. On an earlier board for THE GOOD EARTH, Seedream 5.0 Pro was given a dressed location picture and returned it with her left out 5 times in 54. When the shot is hers, pass a cropped background.

## The first frame of a singing shot

The [lip-sync model](singing-shot.md) starts from this still, so the still decides whether the mouth can sync. hello, world's block, with one shot's expression line:

```prompt
SINGING FRAME: this image is the first frame of a lip-synced singing shot. Her face is large and sharp (chest-up or closer, eyes-to-chin about 18 percent of the frame height unless the scene says otherwise), turned toward the camera (front or a slight three-quarter angle, never profile) with her eyes on the lens; her mouth, chin and eyes are completely clear (no hand, hair strand, wire, object or hard shadow across them); her lips are just parted or gently closed, a breath before she sings. Her expression and head angle follow the EXPRESSION line exactly; no stiff symmetrical passport-photo pose, no chin-down look from under the visor, no smirk, no narrowed or heavy-lidded eyes unless the EXPRESSION says so. EXPRESSION: just woken, curious and a little uncertain: eyebrows slightly raised, eyes fully open and soft with clear catchlights, lips just parted and relaxed, head tilted a few degrees, a hint of wonder.
```

- Write placement, camera height and expression per shot. One shared "she sings to camera" paragraph gave hello, world the same centred, chin-down frame every time.
- Her face needs at least 15 to 18 percent of the frame height. ADA LOVE had a medium singing shot that would not sync because the mouth was small. Go closer.
- Keep hands and objects away from her face and add an acting line. Without one the image model poses her: a tilted head, a chin on a hand, a microphone.

Our acting line, used since NOT ABOVE YOU, says no head tilt, so leave out the tilt this expression line asks for. ADA LOVE's two lines for the same job:

```prompt
She is singing: lips parted on a word, a natural singing mouth, sincere and strong.

Her arms hang relaxed at her sides and her hands are below the bottom edge of the frame: no hands or fingers visible anywhere.
```

## Text and flags

- **No words in stills.** Lettering in a generated image garbles at random. Our films draw every word later, and the rules block says so: "no text anywhere: no letters, words, numbers, logos, watermarks or signatures".
- **Allow the marks you need by name.** ADA LOVE's block ends "except fine engraved numerals on brass wheels".
- **The small flag on her chest.** hello, world's first stills drew it as a red field with a diagonal cross, which reads as a different flag. The ID block now describes it stripe by stripe. Check it at full size.
- **Lettered references leak.** We keep her lettered profile card out of the references for that reason.
- **Landmarks arrive unasked.** In [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/) lookalikes of real landmarks grew into an invented plaza. Name them as absent.

## Image models we have used

Only what our notes record, from a small number of takes.

### GPT Image 2.5

Ten of the twelve films drew their stills on it: stills at 2048x1152 or 3840x2160 and sheets at 3840x2160 on most films, at quality xhigh or max. References go in as numbered images, each with its line. Its habits in our stills:

- It adds onlookers to wide shots.
- It spreads one person's costume line to everyone in the frame.
- It puts a salute or a patch on the wrong arm in back views.
- An edit redraws the whole image, inside a mask as well. "Repaint Image 1 exactly, with these changes only" worked for removing and replacing things and failed for swapping small props between hands.

### The image tool in the Codex CLI

hello, world and [WANTED](https://si01.agenc.ag/films/wanted/) used it at 1672x941, its largest size then. Our files do not record which image model sat behind it.

### Seedream 5.0 Pro

Used for an earlier board of THE GOOD EARTH. In a one-take comparison on one key frame it drew her tallest and slimmest, and GPT Image 2.5 staged the frame best. It took up to ten reference images and at most 4.62 megapixels (2848x1600 at 16:9). It copied location pictures, added a second sword, and a second edit on an edit mottled black skies.

### Midjourney

Our own Midjourney images started a board of THE GOOD EARTH that was replaced. Our notes from November 2026: version 8.2, an edit model that takes up to four reference images, and video with no audio and no lip sync, so she cannot sing on camera there. Check these before relying on them.

### Grok Imagine

Our own Grok Imagine images made the first storyboard of [ZERO, ONE](https://si01.agenc.ag/films/zero-one/).

### Nano Banana Pro and FLUX.2 dev

WANTED used Nano Banana Pro for frame edits and a FLUX.2 dev detail pass for enlarging. The detail pass applied its prompt to every tile: naming one person's eye colour gave it to everyone.
