# Scars

Avoid the mistakes that cost us real time on twelve films, using the rule each one left behind.

## The short version

- Lock the story, the look and the stills before you make video. Most of what cost us time was decided before the expensive step.
- A model follows the reference image over the prompt. When something keeps coming back, fix the image.
- A video model animates a defect in the still faithfully. Check hands and faces at full size first.
- Say what is absent as a plain fact. Describe a thing that must not move by what it is made of.
- Measure every take: its first frames, its cadence, its sync, and the frame where the action lands.
- Anything sung or spoken on camera goes to a lip-sync model with a vocal slice you have checked.
- Fix a delivered film by splicing, and prove the rest did not change.

Each entry says what we saw, why it happened, and the rule we keep now.

## Story and song

- **A cut nobody had argued with.** A draft cut of 72 takes was rejected whole. On the next attempt three critics read the treatment first, and found that the keeper wanted nothing and the turn revealed nothing. Critics now read every treatment before a picture exists. [THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/)
- **A montage where a story should be.** The first board was 104 panels cut on the beat, with no tension. A beat grid orders pictures and does not connect them. We agree an arc for each section, then build and lock one section at a time. [ADA LOVE](https://si01.agenc.ag/films/ada-love/)
- **Pictures that illustrated the lyric.** Everything after 0:44 of the first version was people kneeling. The version that worked follows one girl for thirteen years, and the lyric only has to rhyme with it. [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/)
- **A new song under a finished board.** The song was replaced after 88 stills were boarded. The cut was data, so we re-timed it by lyric line, kept every approved image and added 11. [THE FIRST LIGHT EVER SPOKEN](https://si01.agenc.ag/films/first-light/)
- **Unearned feeling.** Cheering crowds, a laughing child and frequent tears were cut. Quiet reactions read better, and one tear in a whole film, on someone else's face, lands harder than many. In new work she does not cry. [hello, world](https://si01.agenc.ag/films/hello-world/)

## Look and sheets

- **A film drawn before its look was locked.** The first version skipped the look lock. It was rejected as rushed, and an audit counted 7 blockers and 121 major faults. The look lock is now a long base prompt and one anchor image that carries technique only, proved on two unrelated scenes. [WILL I BE OKAY](https://si01.agenc.ag/films/will-i-be-okay/)
- **A look that lost in motion.** Ink and watercolour won as stills and read as unfinished once it moved. We animate one shot before a look lock. [WILL I BE OKAY](https://si01.agenc.ag/films/will-i-be-okay/)
- **A sword in every shot.** The first sheet showed her sword, so the sword came back in shots without it. The model follows the picture over the words. We fix the reference image. [hello, world](https://si01.agenc.ag/films/hello-world/)
- **People who changed between scenes.** That was the main fault of a rejected cut. Now every recurring person and place gets a sheet before the first shot, and every frame is drawn from the sheets. This film has eight people and nine places. [THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/)
- **A reference that brought its room along.** A docked-cockpit reference put the dock outside every in-flight window. A reference carries its place and costume with it, so the prompt names what must differ. [WANTED](https://si01.agenc.ag/films/wanted/)

## Stills

- **Defects the video kept.** An arm bent the wrong way, a missing mouth and a thumb with knuckles on both sides all began in the still. We zoom into every hand and face before a take is made. [THE GOOD EARTH](https://si01.agenc.ag/films/the-good-earth/)
- **Five redraws of one hand.** A chrome thumb on the wrong side survived five redraws. A new composition with no hands replaced the shot. After one failed fix we change the composition. [THE FIRST LIGHT EVER SPOKEN](https://si01.agenc.ag/films/first-light/)
- **A microphone nobody asked for.** The image model put a microphone in her hand, and it reached a take because it sat on the boundary between two contact-sheet pages. We say what is absent and read sheets page by page. [ATTENTION IS ALL YOU NEED](https://si01.agenc.ag/films/attention-is-all-you-need/)

```prompt
she holds nothing: no microphone anywhere, her hands are lowered and out of frame, nothing near her face.
```

## Motion

- **A jolt at every cut.** Each image-to-video take opened on its still and zoomed about 0.7 % over frames 0 to 3. We measure the first frames of every take and rebuild or trim them. The median went from 0.394 % to 0.023 %. [WILL I BE OKAY](https://si01.agenc.ag/films/will-i-be-okay/)
- **Twelve frames of motion in twenty-four.** A take came back with every frame held twice. We measure cadence on every take, and interpolating the held frames repaired this one. [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/)
- **Eyes that opened the wrong colour.** Her eyes were closed in the first frame, so the video model invented grey-green irises. When a first frame hides something, we also give a last frame that shows it. [ATTENTION IS ALL YOU NEED](https://si01.agenc.ag/films/attention-is-all-you-need/)
- **Eyes that glowed.** Video models light up red irises, which puts her [out of uniform](../character.md). Every video prompt now carries an eyes clause. [Absolutely Right](https://si01.agenc.ag/films/absolutely-right/)

```prompt
Her irises are a deep, dark crimson, matte and textured like real eyes, exactly as dark as in the first image; no light ever comes from them; the whites of her eyes stay white.
```

- **A painting that blinked.** A boy painted on glass blinked in sung takes, and "do not blink" did not stop it. Writing him as a material did. [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/)

```prompt
The boy is a flat painting on the glass: nothing in his face ever moves; his painted eyes stay open and fixed on her the whole time; he never blinks, never lowers his eyes and never changes expression.
```

- **A motorcycle sliding sideways.** Four riding shots were drawn side-on with a road that bent away into depth, and the bike animated as a sideways slide. We draw the road parallel to the vehicle. [ZERO, ONE](https://si01.agenc.ag/films/zero-one/)
- **One move in three takes.** A camera move stitched from three takes read as three shots. One continuous shot is one generation. [ADA LOVE](https://si01.agenc.ag/films/ada-love/)

## Singing

- **Speech on the wrong model.** Three runs of talking shots on a general video model came back re-timed or silent. Anything spoken goes to a lip-sync model from the first take. [WHAT YOU BRING](https://si01.agenc.ag/films/what-you-bring/)
- **A mouth with no voice.** A sung close-up sat where the vocal stem is silent for 4.7 s. We look at the stem before a shot is given to a singer. [WILL I BE OKAY](https://si01.agenc.ag/films/will-i-be-okay/)
- **Every sung frame the same.** One shared block for singing to camera made every sung still centred with the same look. Each sung frame gets its own placement, camera height and expression, with the face at least 15 to 18 % of the frame height. [hello, world](https://si01.agenc.ag/films/hello-world/)
- **Held notes cut short.** Muting the gaps between words cut held vowels, and three takes were sliced again. We silence the slice outside the phrase only. [Absolutely Right](https://si01.agenc.ag/films/absolutely-right/)

## Cut

- **Cuts on the beat that missed the kick.** In the drum sections, cuts snapped to the beat grid fell on a kick 36 times out of 87. We found which beats the kick is on and moved them: 85 of 87. [WANTED](https://si01.agenc.ag/films/wanted/)
- **Events that land late.** Generated takes put the action later than the prompt says. We find the frame where it happens and cut on that frame. [ZERO, ONE](https://si01.agenc.ag/films/zero-one/)
- **A doubled first frame.** 19 shots opened on a repeated frame, because an input seek landed between frames. We decode frame 0 at the nearest real frame of the take. [Absolutely Right](https://si01.agenc.ag/films/absolutely-right/)

## Post

- **Thirty graphics on faces.** The first face check found 30 overlaps nobody had seen. A detector checks every render. [Absolutely Right](https://si01.agenc.ag/films/absolutely-right/)
- **A readout that shook.** A tracked graphic followed the detector frame by frame and stepped up to 1.25 px a frame. Tracked graphics follow a path fitted over the whole shot. [NOT ABOVE YOU](https://si01.agenc.ag/films/not-above-you/)
- **Light that veiled the art.** Rays and bloom lifted the shadows by 10 to 30 levels. Every treatment is judged against the clean frame at full size. [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/)
- **A finish that changed her eyes.** A film-print finish turned her crimson eyes amber. The drawn picture shipped clean. [WHAT YOU BRING](https://si01.agenc.ag/films/what-you-bring/)

The rules these left are in [Post](post.md).

## Delivery

- **A warm colour shift.** ffmpeg converted RGB to YUV with the BT.601 matrix in a file tagged BT.709. We set the matrix on both sides of every conversion. [CAN MACHINES THINK](https://si01.agenc.ag/films/can-machines-think/)
- **A frame lost at the cuts.** A slideshow built with ffmpeg's concat demuxer cut one frame early at 81 of 127 cuts. For a frame-exact build we pipe raw frames. [WANTED](https://si01.agenc.ag/films/wanted/)
- **A fix after delivery.** Two riding shots were flagged in the delivered film, and an audit found two more. We spliced in only the changed frames and proved every other frame hash-identical, with the audio bit for bit. [ZERO, ONE](https://si01.agenc.ag/films/zero-one/)
