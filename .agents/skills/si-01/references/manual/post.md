# Post

Put graphics and sung words over a locked cut so they stay off faces, land on the word, read on a phone and leave the art alone.

## The short version

- Post starts after cut lock. Graphics are drawn on top of the finished picture and never bury it.
- Nothing sits on a face. Check the rendered file with a face detector.
- Every sung word appears on the frame it is sung, in the lyric sheet's exact words, and stays until its line clears. Type changes state once and never blinks.
- Every number on screen is measured or a checked fact.
- Colours and typefaces come from the film itself.
- A graphic that follows something in the picture rides a path fitted over the whole shot.
- Read a frame at phone width before you ship.
- A finish goes on last and is judged against the clean frame at full size.

## How the work runs

1. Lock the cut and keep the clean picture as its own file.
2. Make a contact sheet of frames from across the whole film. Take the palette from those frames, choose two or three typefaces, and write the design down in a page. That page is the design lock.
3. Build the graphics one section of the song at a time.
4. Render the whole film, review it once and fix what the review found. [THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/) had eight blocking notes, and all eight were fixed.
5. Add a finish if the film needs one. Then deliver.

We draw the layer in code: Python with the Skia library, and Manim for the equations in [ADA LOVE](https://si01.agenc.ag/films/ada-love/). Any compositor that can place type by frame number from a list of word times will do the same job.

## Keep words out of the picture

Image and video models misspell. On [WANTED](https://si01.agenc.ag/films/wanted/) the lettering on a hull and on an arm came back misspelled and had to be redrawn in post. So the stills carry no words, and every word is drawn later.

This block is in the still prompts of [Absolutely Right](https://si01.agenc.ag/films/absolutely-right/):

```prompt
Every screen, sign, scoreboard and phone screen is blank (screens glow plain, with no picture and no words); all words are drawn later.
```

This one went into the stills of ADA LOVE:

```prompt
No text anywhere: no letters, words, numbers, labels or watermarks, except fine engraved numerals on brass wheels.
```

Leave room for type when the still is composed. The opening still of [WHAT YOU BRING](https://si01.agenc.ag/films/what-you-bring/) puts her face on the right two thirds of the frame and ends its scene description with this:

```prompt
Behind her an endless mirror-still salt flat reflects a sky of gold, peach and lavender clouds, melted into creamy bokeh, a few flecks of golden light drifting. Open space on the left.
```

## On top, and never on a face

The picture under the graphics is the approved art. On [hello, world](https://si01.agenc.ag/films/hello-world/) we tried a halftone treatment, a face mesh, eye crosshairs and detection boxes around the characters. All of them came out as noise. Counters, callouts, panels and stamps stayed.

Check faces with a detector, such as the face detector in OpenCV or MediaPipe. The first face check on Absolutely Right found 30 overlaps nobody had seen, and the final had none in 1,720 checked frames. Our limit is that a graphic may cover at most 4 % of a face box. A face the detector cannot find, such as a helmet, is marked by hand.

Place graphics from the take, never from the still. On WHAT YOU BRING the close-ups pushed in and her face grew, so every overlay was placed again from face boxes measured on the takes. On ADA LOVE the lyric type covered the picture until it moved low and left at 56 px, and the glass words "LOOK, IT'S DONE" moved off her head.

THE GOOD EARTH allows one graphic device a shot and nothing over her face or the Earth.

## Every sung word, on its word

The takes carry no lyric. The words are drawn in code from two files: the lyric sheet, and the start time of each word from the song map in [The song](song.md).

- Where a lyric sheet exists, the text is the sheet's, letter for letter. ZERO, ONE had none, so its words were set from a transcript checked by ear.
- A word appears on the frame of its first sound and stays until the whole line clears. On Absolutely Right every word's first frame sat between 41.3 ms early and exactly on time. One frame at 24 fps is 41.7 ms.
- Nothing flickers between words. Each element changes state once.
- Count the result. [The kit's](https://si01.agenc.ag/kit/) `si01.py words` reads every word back out of its subtitle file before it draws anything, and stops if the count or any word's frame differs from the song map. Then read the render against the lyric sheet line by line.

| Film | Sung words drawn |
|---|---|
| Absolutely Right | 201 of 201 |
| [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/) | 238 of 238 |
| [ATTENTION IS ALL YOU NEED](https://si01.agenc.ag/films/attention-is-all-you-need/) | 573 of 573 |
| [ZERO, ONE](https://si01.agenc.ag/films/zero-one/) | 584 of 584 |
| THE GOOD EARTH | 750 of 750 |
| [THE FIRST LIGHT EVER SPOKEN](https://si01.agenc.ag/films/first-light/) | 825 of 825 |

WANTED is an exception. Full lyrics over its photographed picture were dropped, and text stayed only where a log is being recorded.

Three things went wrong with timing and placement:

- Word times were wrong at the source. On ADA LOVE four timing sources were compared word by word, and 15 words moved, the worst by 2.5 s. On THE FIRST LIGHT EVER SPOKEN a repeated line shifted the automatic alignment, and three lines were placed by hand on the vocal stem.
- A card grew late. On [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/) each new row of words hung under the card's edge for a few frames. Now the card opens room for a row before the row lands.
- A line had to move on a cut. On ZERO, ONE a word landed two frames before a cut, and a person stood in that spot in the next shot. A hard jump left a two-frame flash, so the old position fades over the new shot's first two frames.

## Real data only

What three of our films put on screen:

- ATTENTION IS ALL YOU NEED ran its own lyric through GPT-2 XL. The token ids, probabilities and losses on screen are that model's output, each labelled with its source.
- ADA LOVE runs the 25 operations of Note G on screen, one row a beat.
- THE FIRST LIGHT EVER SPOKEN draws the hydrogen line at 1420.4058 MHz and the 1977 printout 6EQUJ5.

## Colours and type from the film

The palette is sampled from the film's own frames, and each colour gets one job. CAN MACHINES THINK sets its type in ivory with a gold accent and takes its device colours from the stained glass. In ATTENTION IS ALL YOU NEED gold is the data colour and crimson is the one accent. THE GOOD EARTH has one blue, and it is used only for the Earth.

The graphics belong to the story's world. In ZERO, ONE they are the system that watches her, and they end on the frame the ring goes dark. The first post layer of ATTENTION IS ALL YOU NEED passed every check and was rebuilt anyway. It put the same boxes in the same place shot after shot.

## Moving graphics

A graphic pinned to a per-frame detection shakes. On NOT ABOVE YOU a readout followed the detector's eye line and stepped up to 1.25 px a frame, while the window it marked glided at 0.5 px a frame.

Track the thing, fit one smooth curve through the track over the whole shot, and draw from the curve. Draw moving type at sub-pixel positions, since type snapped to whole pixels stair-steps. After the fix the same readout's steps averaged 0.16 px. Tracked graphics on Absolutely Right wobble at most 0.086 px rms.

To check, track the graphic and a patch of picture beside it in the rendered file. Their frame-to-frame motion should match.

## Phone width

Scale a frame to 390 px wide and read it. Our floors at 1080p are 56 px for sung words and 22 px for small monospaced type. A value that must be read on a phone needs about 54 px.

Check frame 0 the same way, because it is the thumbnail. It is complete at full opacity, with no fade in.

## When a finish helps, and when it hides the art

A finish helps a photographic film. WANTED carries a film curve, halation and 35 mm grain, with streaks on seven shots and never over a face. THE GOOD EARTH softens only its crispest generated takes and leaves the real archive film alone. Light grain also protects an upload: on CAN MACHINES THINK a deband with 2 px grain took a banding score on the platform encode from 1.30 to 0.38.

Drawn art is where a finish does damage. On WHAT YOU BRING a film-print finish tanned her skin and turned her crimson eyes amber, and grain alone still muted the irises. The film shipped clean. On CAN MACHINES THINK light rays and bloom lifted the shadows by 10 to 30 levels and veiled the art.

Texture goes under the graphics. hello, world carries grain and an LED screen pattern on the footage only, so the type on top stays crisp.

Put the finished frame beside the clean frame at 100 %. Look at her eyes first. They are crimson and they never glow, as [her regulation](../character.md) says. If the shadows have lifted or a colour has moved, the finish comes off.

The mistakes behind these rules are in [Scars](scars.md).
