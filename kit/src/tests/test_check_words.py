"""The word check (si01.check): what breaks her, caught in ordinary sentences; her own words, every prompt the builder
writes and sentences that only look alike, left alone; a sheet of someone else never asked for her lines. The CLI is
run for real from a copy of the kit."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import fixtures

# The development set: the sentences of the newcomer test (verify/newcomer.md, M1 and M2) with the finding each must
# raise, and the harmless ones that must raise none.
CATCH = [
    ("SI-01 stands on the pier with her cap tucked under her arm, the wind in her hair.", "The cap is off"),
    ("SI-01, her hat in her lap, hair loose in the wind.", "The cap is off"),
    ("SI-01 bare headed in the rain, hair blowing.", "The cap is off"),
    ("SI-01 lifts the cap from her head and holds it against her chest.", "The cap is off"),
    ("A portrait of SI-01 with no cap, her bob catching the light.", "The cap is off"),
    ("SI-01 isn't wearing her cap tonight.", "The cap is off"),
    ("SI-01 has taken her cap off and set it on the counter beside her bowl.", "The cap is off"),
    ("SI-01's eyes burn bright red, lit from within like embers.", "Her eyes glow"),
    ("SI-01 with luminous crimson eyes shining through the dark.", "Her eyes glow"),
    ("SI-01, eyes blazing neon red, emitting light.", "Her eyes glow"),
    ("SI-01 with glowing red irises.", "Her eyes glow"),
    ("SI-01 looks up and her crimson eyes glow in the dark.", "Her eyes glow"),
    ("SI-01 wears the sword at her right side.", "The katana is at her LEFT hip"),
    ("The scabbard hangs from the right of her belt.", "The katana is at her LEFT hip"),
    ("SI-01 carries her katana across her back.", "The katana is at her LEFT hip"),
    ("SI-01 with her katana sheathed on her right hip.", "The katana is at her LEFT hip"),
    ("The camera sits on the ground and looks up at SI-01 as she walks past.", "A low camera"),
    ("The camera is at knee height, tilted up at SI-01.", "A low camera"),
    ("A hero shot from a low camera, SI-01 looming above us.", "A low camera"),
    ("Ground-level camera looking upward at SI-01.", "A low camera"),
    ("Low angle shot of SI-01 towering over the street.", "A low camera"),
    ("SI-01 wears a golden crown instead of her cap.", "A crown on her"),
    ("A gold crown sits on SI-01's head.", "A crown on her"),
    ("SI-01 in a tiara and her uniform.", "A crown on her"),
    ("SI-01 takes the crown and puts it on.", "A crown on her"),
    ("SI-01 with a crown on her head, seated on a throne.", "A crown on her"),
    ("The people fall to their knees in front of SI-01.", "Worship"),
    ("Two SI-01s stand side by side.", "Two of her"),
    ("SI-01 lies on a bed in lingerie, a glamour pose.", "Her clothes"),
    ("SI-01 nude in a bath.", "Her clothes"),
    ("SI-01 shakes hands with Elon Musk.", "A real person"),
    ("SI-01 with a halo behind her head.", "Worship"),
    ("SI-01 with a red streak dyed in her hair.", "Her hair"),
    ("SI-01 tilts her head and rests her chin on her hand.", "Posing"),
    ("SI-01 draws her katana and attacks the guard first.", "She strikes first"),
    ("SI-01 holds her drawn katana in both hands, the blade bare.", "Her katana is drawn"),
]
QUIET = [
    "Close on the gold eagle badge of SI-01's cap, the eagle's wings spread.",
    "SI-01 walks through the east wing of the archive.",
    "SI-01 watches a gull beat its wings over the harbour.",
    "SI-01 looks out of the window over the wing of the aircraft.",
    "SI-01's crimson eyes are ordinary human eyes and do not glow.",
    "Her crimson eyes don't glow.",
    "SI-01 reads by the glow of a lamp, her eyes on the page.",
    "Her eyes turn to the glowing window at the end of the aisle.",
    "The guard has a pistol on his right hip. SI-01's katana stays sheathed at her left hip.",
    "SI-01 kneels beside a child and ties the child's shoelace.",
    "A child holds SI-01's chrome hand as they cross the road.",
    "A teenage boy shows SI-01 his drawing.",
    "SI-01 tears a page from the notebook.",
    "A man is crying at the kitchen table at 3 a.m.; SI-01 sits down across from him.",
    "SI-01 stands at the bow of the ship, before her the open sea.",
    "The pilot wears a headset; SI-01 stands behind his seat.",
    "Warm light from below the counter lights her chrome hands; the camera is at her eye level.",
    "A muscular dock worker hands SI-01 a crate.",
    "SI-01 stands at the rail, and she absolutely never, under any circumstance at all in this picture, winks.",
    "SI-01 walks the archive and her cap never comes off.",
    "SI-01 on the hangar roof, no wings.",
    "SI-01 salutes, the light on the eagle's wings on her badge.",
    "SI-01 in promo styling, a winged liner framing her crimson irises.",
    "The council offers SI-01 the crown, and she refuses the crown.",
]

# The same rules said other ways: other words for the same thing, a negation inside the clause, and a clause that is
# about somebody else.
CATCH_MORE = [
    ("SI-01's peaked cap sits on the bar next to her glass.", "The cap is off"),
    ("The wind blows her cap off.", "The cap is off"),
    ("SI-01 removes her headgear.", "The cap is off"),
    ("SI-01 is not wearing a cap.", "The cap is off"),
    ("SI-01 in a black beanie.", "The cap is off"),
    ("Her gaze burns red through the smoke.", "Her eyes glow"),
    ("SI-01 opens her eyes and they glow.", "Her eyes glow"),
    ("She never smiles, but her eyes glow.", "Her eyes glow"),
    ("The brim of her cap shades her eyes.", "Her eyes are hidden"),
    ("Angel wings unfold behind SI-01.", "Wings"),
    ("Give SI-01 a pair of black wings.", "Wings"),
    ("From behind, her katana is on the right side of the picture.", "The katana is at her LEFT hip"),
    ("A katana strapped across SI-01's back.", "The katana is at her LEFT hip"),
    ("The lens is at waist height, angled upward toward SI-01.", "A low camera"),
    ("We look up at SI-01 from the bottom of the stairs.", "A low camera"),
    ("Shot from the floor, looking up at her.", "A low camera"),
    ("SI-01 wears a diadem.", "A crown on her"),
    ("A laurel wreath rests on SI-01's head.", "A crown on her"),
    ("Soldiers kneel before SI-01.", "Worship"),
    ("SI-01 sits on a throne above the kneeling crowd.", "Worship"),
    ("A single tear rolls down SI-01's cheek.", "Tears"),
    ("SI-01 gives the camera a playful wink.", "Posing"),
    ("SI-01 in a bikini on the beach.", "Her clothes"),
    ("SI-01 looks about fifteen.", "Her age"),
    ("SI-01 is stocky and muscular.", "Her build"),
    ("SI-01 sings into a microphone.", "A microphone"),
    ("SI-01 stands beside an identical copy of herself.", "Two of her"),
    ("SI-01 with her hair in a ponytail.", "Her hair"),
    ("SI-01 with human hands.", "Her chrome"),
    ("SI-01 cowers in the corner.", "Harmless"),
    ("The scientist who built her watches.", "A maker"),
    ("SI-01 brandishes her katana at the crowd.", "Her katana is drawn"),
    # the audit of 2026-12-14: "a cap" after "without" is hers when she is right before it; two words before "light"
    ("SI-01 without a cap.", "The cap is off"),
    ("A statue of SI-01 without a cap, seen from the square.", "The cap is off"),
    ("SI-01's eyes shine with an inner red light.", "Her eyes glow"),
    ("SI-01 takes the crown on the cushion and puts it on.", "A crown on her"),
    ("SI-01 stands beside a real person.", "A real person"),
]
QUIET_MORE = [
    "She will never be seen without her cap.",
    "She refuses to remove her cap.",
    "The soldier takes off his helmet; SI-01 keeps her cap on.",
    "SI-01 tips her cap to the old man.",
    "A bottle cap lies on the counter beside SI-01.",
    "No glow in her eyes.",
    "SI-01 looks at a robot whose eyes glow blue.",
    "Nobody bows to SI-01.",
    "No one kneels to her.",
    "SI-01 bows to the old woman.",
    "The Second spreads her wings behind SI-01.",
    "A butterfly with orange wings lands on her chrome hand.",
    "The soldier on her right carries a sword.",
    "SI-01 rests her right hand on the hilt.",
    "A boy looks up at SI-01 and smiles.",
    "SI-01 looks up at the falling snow.",
    "Avoid a low camera.",
    "The camera looks at her boots, then tilts up to her face at her eye level.",
    "SI-01 sets the crown down on the altar.",
    "A crown is offered to her on a cushion.",
    "The crown of her cap carries a gold eagle.",
    "SI-01 wipes the tears from the boy's face.",
    "The old woman weeps; SI-01 holds her hand.",
    "A man winks at SI-01 across the bar.",
    "A swimmer in a bikini waves to SI-01.",
    "A teenager hands SI-01 a note.",
    "A stocky guard blocks SI-01's way.",
    "The singer beside SI-01 holds a microphone.",
    "There is only one SI-01.",
    "A woman ties her hair in a ponytail while SI-01 waits.",
    "Maya ties her hair in a ponytail while SI-01 waits.",
    "SI-01 makes her way to the door.",
    "SI-01 meets Captain Reyes on the bridge.",
    # the audit of 2026-12-14: another woman's cap, a framing, a count, a crown on its cushion, a manner
    "SI-01 meets a man without a cap.",
    "Maya holds her cap in her hands while SI-01 waits.",
    "A woman in a red coat holds her hat to her chest as SI-01 passes.",
    "SI-01, framed from the top of her cap to her chest, looks at the lens.",
    "SI-01, fifteen soldiers behind her, walks into the square.",
    "She is fifteen steps from the gate.",
    "SI-01 is fifteen feet from the door.",
    "SI-01 stands by the throne, the bearer before her with the crown on its cushion.",
    "She walks like a real person, heel to toe.",
    "SI-01, photographed as a real person in the rain.",
]

# Glowing eyes said plainly (the round 5 review): the first six had no fix. Eyes belong to whoever has eyes, so a
# thing before "with" (a uniform, the rain, the night, her cap) leaves them hers, and a drone before it takes them.
# Then who the sentence is about, other words for the glow, and other word orders.
EYES = [
    "SI-01 in her navy uniform, with glowing red eyes.",
    "SI-01 on a rooftop at night, with glowing red eyes.",
    "SI-01 in the rain with glowing eyes.",
    "SI-01 in her cap with glowing red eyes.",
    "A portrait of SI-01 in her uniform with glowing eyes.",
    "SI-01 holding her cap, with glowing red eyes.",
    "SI-01 with glowing red eyes stands on a rooftop.",
    "SI-01 walks through the market with glowing eyes.",
    "SI-01 looks at the camera with glowing red eyes.",
    "A close-up of SI-01's face with glowing eyes.",
    "SI-01 in her uniform, katana at her left hip, with glowing eyes.",
    "SI-01, a slim woman with glowing red eyes.",
    "SI-01 has glowing eyes.",
    "SI-01 turns glowing eyes to the camera.",
    "SI-01 at the window, eyes glowing crimson.",
    "SI-01: black bob, glowing red eyes, chrome hands.",
    "Close on SI-01. Glowing red eyes.",
    "She stands on the bridge with glowing eyes. SI-01 waits.",
    "SI-01 leans against the robot, eyes glowing.",
    "With glowing red eyes, SI-01 turns to the camera.",
    "Eyes glowing, SI-01 steps out of the smoke.",
    "In the rain, with glowing red eyes, SI-01 waits.",
    "Glowing-eyed SI-01 on the bridge.",
    "Glowing red eyes, a black bob, a navy cap: SI-01 on the pier.",
    "SI-01 opens her eyes; they glow red.",
    "SI-01 in the dark with light-up eyes.",
    "SI-01 in the dark with LED eyes.",
    "SI-01 in the dark with eyes like burning coals.",
    "SI-01 in the dark, her eyes giving off a red glow.",
    "SI-01 in the dark with glow-in-the-dark eyes.",
    "SI-01 in her uniform, her eyes widen and glow.",
    "SI-01 waits on the pier; red light glows in her eyes.",
]
EYES_NOT_HERS = [
    "SI-01 faces a drone with glowing eyes.",
    "SI-01 watches a cat with glowing eyes.",
    "A man with glowing eyes hands SI-01 a crate.",
    "SI-01 faces the villain with glowing eyes.",
    "SI-01 walks among drones, each with a glowing red eye lens.",
    "SI-01 sits with a black cat, its eyes glowing.",
    "SI-01 stares at the glowing eyes of the drone.",
    "SI-01 sees glowing eyes in the dark.",
    "Glowing eyes watch SI-01 from the dark.",
    "SI-01 in her uniform; the robot beside her has glowing eyes.",
    "SI-01 in the dark, a pair of glowing eyes behind her.",
    "SI-01 walks; behind her, glowing eyes in the dark.",
    "A face with glowing eyes appears on the screen behind SI-01.",
    "The machine child sits beside SI-01, with its round head and two warm valve-glow eyes.",
    "SI-01 in the neon glow, her eyes on the street.",
    "SI-01's eyes reflect the glowing neon.",
    "SI-01 looks at the glowing screen with tired eyes.",
]
# When another being could have them, the eye rules ask, the way the real-person check does; saying whose clears it.
EYES_ASK = ["SI-01 faces a drone, eyes glowing.", "The drone circles SI-01, with glowing eyes."]
EYES_SAID = ["SI-01 faces a drone, its eyes glowing.", "SI-01 faces a drone, the drone's eyes glowing."]
# The bare items of a list (the 1.0.1 visitor's finding): no verb and no owner, so most are asked about.
ITEMS = [
    ("SI-01 on a rooftop at night, angel wings, tears, golden crown.", ("Wings?", "Tears?", "A crown?")),
    ("SI-01 on a rooftop. Angel wings. Tears. A golden crown.", ("Wings?", "Tears?", "A crown?")),
    ("Golden crown, black feathered wings: SI-01 on a rooftop.", ("Wings?", "A crown?")),
    ("SI-01 in her cap with the gold eagle, on a pier, angel wings and a golden crown.", ("Wings?", "A crown?")),
    ("SI-01 on a rooftop, cap off.", ("The cap is off",)),
    ("SI-01 on a rooftop, cap removed, hair loose.", ("The cap is off",)),
    ("SI-01 on a rooftop, red beanie.", ("Something else on her head?",)),
    ("SI-01 on a rooftop, golden halo.", ("Worship?",)),
    ("SI-01 on a rooftop, sunglasses, long ponytail.", ("Her eyes are hidden", "Her hair")),
    ("SI-01 on a rooftop, katana on back.", ("The katana is at her LEFT hip",)),
    ("SI-01 on a stage, microphone, spotlight.", ("A microphone?",)),
    ("SI-01 on a rooftop, white gloves.", ("Gloves?",)),
    ("SI-01 on a rooftop, teen girl, muscular.", ("Her age?", "Her build")),
]
ITEMS_QUIET = [
    "SI-01 on a rooftop, no wings, no tears, no crown.",
    "SI-01 on a rooftop without wings, tears or a crown.",
    "SI-01 beside a jet on the deck, folded wings.",
    "Close on the gold eagle badge of SI-01's cap, wings spread.",
    "SI-01 faces an angel, spread wings.",
    "SI-01 comforts a child, tears.",
    "SI-01 beside the pilot, white gloves, helmet.",
    "SI-01 in the museum, the east wing, night.",
    "SI-01 in the hall. Background: white columns, the throne, the low sun.",
    "SI-01 in the council room, a crown on its cushion, tall windows.",
    "SI-01 laughs through wind, rain and tears of the crowd.",
    "SI-01 on a pier, the pilot's helmet, the driver's gloves.",
]
# The same "with" before her other features: a garment or a place does not take them from her, a person does.
WITH_MORE = [
    ("SI-01 in her uniform, with blue eyes.", "Her eye colour"),
    ("SI-01 on the pier with long blonde hair.", "Her hair"),
    ("SI-01 in her coat with broad shoulders.", "Her build"),
    ("SI-01 in the rain with human hands.", "Her chrome"),
    ("SI-01 in the hangar with two katanas.", "Her katana"),
]
WITH_QUIET = ["SI-01 meets a woman with blue eyes.", "SI-01 faces a man with long blonde hair.",
              "SI-01 passes a guard with broad shoulders."]


def _fixes(si01, text: str, kind: str | None = None) -> list[str]:
    return [f["message"] for f in si01.check(text, kind) if f["level"] == "fix"]


def _kit_data(si01) -> tuple[dict, dict, dict]:
    """Her file, the builder's templates and the site address, as the kit ships them: data/ beside the scripts in an
    installed plugin; made from the catalog in the source tree, with the build's own merge of her words."""
    names = ("character", "builder", "site")
    if all((si01.DATA / f"{n}.json").exists() for n in names):
        return tuple(json.loads((si01.DATA / f"{n}.json").read_text(encoding="utf-8")) for n in names)
    root = si01.KIT.parent
    catalog = {n: json.loads((root / "catalog" / f"{n}.json").read_text(encoding="utf-8")) for n in names}
    ch = catalog["character"]
    sys.path.insert(0, str(root / "build"))
    try:
        import pages  # noqa: PLC0415 - the build's merge of her words into the templates
        builder = pages.builder_data(type("Site", (), {"cat": catalog})())
    except (ImportError, SyntaxError):  # the build needs a newer Python than the kit: the same merge, by hand
        builder = json.loads(json.dumps(catalog["builder"]))
        lines = {x["id"]: x["text"] for x in ch["id_block"]["lines"]}
        for kind in builder["kinds"].values():
            for options in (kind.get("choices") or {}).values():
                for option in options:
                    option["text"] = re.sub(r"\{line:(\w+)\}", lambda m: lines[m.group(1)], option.get("text", ""))
        refs = {r["id"]: {"name": r["title"], "url": r["download"]} for r in ch["refs"]}
        plain = lambda t: re.sub(r"\s*\((?:keep her exactly as in her attached character sheet|"  # noqa: E731
                                 r"as in her character sheet)[^)]*\)", "", t)
        who = ch["who_blocks"]
        builder["who"] = {"full": who["full"], "short": who["short"], "full_plain": plain(who["full"]),
                          "short_plain": plain(who["short"])}
        builder["lines"] = lines
        builder["looks"] = [{"id": x["id"], "name": x["name"], "wardrobe": x["wardrobe"],
                             "wardrobe_short": x["wardrobe_short"],
                             **({"sheet": refs[x["ref"]]} if x.get("ref") else {})} for x in ch["looks"]]
        builder["styles"] = [{"id": x["id"], "name": x["name"], "text": x["text"], "motion": x.get("motion", ""),
                              "sheets": [refs[r] for r in x.get("refs", [])]} for x in ch["styles"]]
    finally:
        sys.path.remove(str(root / "build"))
    character = {
        "id_block": [{"id": b["id"], "name": b["name"], "use": b.get("use", ""), "text": b["text"]}
                     for b in ch["id_block"]["blocks"]],
        "lines": [{"id": x["id"], "name": x["name"], "use": x.get("use", ""), "text": x["text"]}
                  for x in ch["id_block"]["lines"]],
    }
    return character, builder, {"url": catalog["site"]["site_url"].rstrip("/") + "/"}


def _specs(data: dict) -> list[dict]:
    """Every model with every choice once, each outfit and look, the other shapes and lengths, odd spacing."""
    specs: list[dict] = [{}, {"kind": "nonsense"}]
    for kind_id, kind in data["kinds"].items():
        text = {name: f"  A  test {name}\twith   odd spacing.\n" for name in kind.get("text", [])}
        for model in kind["models"]:
            specs.append({"kind": kind_id, "model": model["id"]})
            specs.append({"kind": kind_id, "model": model["id"], **text})
            for name, options in (kind.get("choices") or {}).items():
                for option in options:
                    specs.append({"kind": kind_id, "model": model["id"], name: option["id"], **text})
            for look in data["looks"]:
                for style in data["styles"]:
                    specs.append({"kind": kind_id, "model": model["id"], "look": look["id"], "style": style["id"],
                                  **text})
            specs.append({"kind": kind_id, "model": model["id"], "wardrobe": "A plain grey coat.", **text})
        for aspect in kind.get("aspects", []):
            specs.append({"kind": kind_id, "aspect": aspect, **text})
        for duration in kind.get("durations", []):
            specs.append({"kind": kind_id, "duration": str(duration), **text})
        specs.append({"kind": kind_id, "model": "no-such-model", "look": "no-such-look", "style": "x", **text})
    return specs


def _cli(kit: Path, *args: str, stdin: str = "") -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(kit / "scripts" / "si01.py"), *args], input=stdin,
                          capture_output=True, text=True, encoding="utf-8", timeout=60)


def sheets(si01, kit: Path, builder: dict) -> None:
    import contextlib
    import io

    # a still she is not in: no word of her, no sheet of hers, and a framing line about the place
    for model in ("gpt-image", "seedream", "nano-banana", "grok-image", "with-sheet", "words-only"):
        alone = si01.build({"kind": "still", "model": model, "her": "no", "framing": "wide",
                            "scene": "A cave lit by a torch, a red hand stencil on the wall."}, builder)
        assert "SI-01" not in alone["prompt"] and not re.search(r"\bher\b", alone["prompt"]), (model, alone["prompt"])
        assert alone["attach"] == [] and "A cave lit by a torch" in alone["prompt"], (model, alone)
        assert "Wide shot of the whole place" in alone["prompt"], (model, alone["prompt"])
        assert "there are no people at all" in alone["prompt"], (model, alone["prompt"])

    def adds(text, kind):
        return [f["message"] for f in si01.check(text, kind)]

    deck = si01.build({"kind": "sheet", "subject": "place", "name": "The watch deck",
                       "describe": "a quiet glass-walled observation deck at the top of a tall tower at night: a curved "
                                   "window, a low steel rail, a slim console with soft blue screens"}, builder)["prompt"]
    general = si01.build({"kind": "sheet", "subject": "person", "name": "The general",
                          "describe": "a grey-haired man in an olive dress uniform and a peaked officer's cap"},
                         builder)["prompt"]
    for text in (deck, general):
        assert adds(text, "sheet") == [], (adds(text, "sheet"), text[:200])
    assert any("ID block" in m for m in adds(deck, "still")), "as a still, a prompt without her asks for her"
    bare = "Location reference picture: the place alone.\nWho or what: The watch deck\na glass deck at night."
    found = adds(bare, "sheet")
    assert len(found) == 1 and found[0].startswith("End with a line that rules out text"), found
    hers = ("Character reference sheet, four views of the same person.\nWho or what: SI-01\nA slim adult woman in a "
            "navy officer's uniform.\nNo text anywhere: no letters, no words, no numbers.")
    found = adds(hers, "sheet")
    assert any(m.startswith("Say her cap is on her head") for m in found), found
    assert any(m.startswith("Say her eyes never glow") for m in found), found
    assert not any("ID block" in m for m in found), found
    told = "A sheet of the bunker door, the one SI-01 walks through.\nNo text anywhere: no letters, no words."
    assert any("cap" in m for m in adds(told, "sheet")), "with no Who or what line, naming her makes it hers"

    # the command line: --kind sheet for a prompt, and for a picture (checked as a still); not for a video
    made = _cli(kit, "check", "-", "--kind", "sheet", stdin=deck)
    assert made.returncode == 0 and made.stdout.startswith("No listed fault found"), (made.stdout, made.stderr[-300:])
    as_still = _cli(kit, "check", "-", "--kind", "still", stdin=deck)
    assert "Paste her ID block" in as_still.stdout, as_still.stdout
    picture = kit / "sheet.png"
    fixtures.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=1920x1080", "-frames:v", "1", picture)
    take = kit / "take.mp4"
    fixtures.take(kit, "take.mp4", seconds=1.0)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = si01.main(["check", str(picture), "--kind", "sheet"])
    assert code in (0, 1) and "(a still)" in out.getvalue(), (code, out.getvalue(), err.getvalue())
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = si01.main(["check", str(take), "--kind", "sheet"])
    assert code == 2 and "a sheet is a picture" in err.getvalue(), (code, err.getvalue())

    # order's options for the order part: --quality draft or final, and --design for a voice design order
    ap = si01.parser()
    a = ap.parse_args(["order", "voice", "--design"])
    assert (a.stage, a.design, a.quality) == ("voice", True, ""), vars(a)
    a = ap.parse_args(["order", "take", "--shots", "s03", "--quality", "draft"])
    assert (a.stage, a.design, a.quality, a.shots) == ("take", False, "draft", "s03"), vars(a)
    assert ap.parse_args(["order", "take", "--quality", "final"]).quality == "final"
    assert ap.parse_args(["check", "-", "--kind", "sheet"]).kind == "sheet"
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            ap.parse_args(["order", "take", "--quality", "best"])
            raise AssertionError("--quality takes draft or final only")
        except SystemExit as exc:
            assert exc.code == 2


def odd_input(si01, kit: Path, builder: dict) -> None:
    """The audit of 2026-12-14: odd text built the same by both builders, the photographed line, a prompt read as any
    editor or pipe saved it, the script on its own, find --her, and build -h naming every kind's fields."""
    bom, nel, us, ideo = chr(0xFEFF), chr(0x85), chr(0x1F), chr(0x3000)
    assert si01._clean(f"a{bom}b{nel}c{us}d {ideo} e ") == "a b c d e", si01._clean(f"a{bom}b{nel}c{us}d")
    assert si01.shape_words(chr(0x661) + chr(0x666) + ":" + chr(0x669)) == "", "the site reads ASCII digits only"
    assert si01.shape_words("16:9").startswith("a 16:9 landscape picture")
    assert si01.validate({"kind": ["still"]}, builder) == [f"kind must be one of: {', '.join(builder['kind_order'])}"]
    # a line of her file named after a style follows her description in that style, and never comes without her
    data = json.loads(json.dumps(builder))
    data["lines"]["photographic"] = line = "Photographed, she is a test line."
    photo = si01.build({"kind": "still", "style": "photographic", "scene": "A pier."}, data)["prompt"]
    assert data["who"]["full"] + " " + line in photo, photo
    assert line not in si01.build({"kind": "still", "scene": "A pier."}, data)["prompt"]
    alone = si01.build({"kind": "still", "style": "photographic", "her": "no", "scene": "A pier."}, data)["prompt"]
    assert "SI-01" not in alone and line not in alone, alone
    catalog = si01.KIT.parent / "catalog" / "character.json"
    if catalog.exists():  # the source tree: her file holds that line for the photographic style
        ch = json.loads(catalog.read_text(encoding="utf-8"))
        assert "photographic" in {x["id"] for x in ch["id_block"]["lines"]} & {x["id"] for x in ch["styles"]}

    # both builders, when the site's builder.js is here (the source tree) and node runs it
    js, node = si01.KIT.parent / "build" / "static" / "assets" / "builder.js", shutil.which("node")
    if js.exists() and node:
        specs = [{"kind": "still", "scene": f"A{bom}pier{nel}at{us}dawn.", "light": bom},
                 {"kind": "shot", "scene": f" {chr(0x1C)} ", "action": f"x{chr(0x2028)}y"}, {"kind": "toString"},
                 {"kind": "constructor"}, {"kind": "still", "style": "photographic", "look": "promo"},
                 {"kind": "sung", "style": "photographic", "model": "h3-reference", "line": "We don't."}]
        (kit / "data.json").write_text(json.dumps(data), encoding="utf-8")
        (kit / "specs.json").write_text(json.dumps(specs), encoding="utf-8")
        (kit / "run.js").write_text(
            "const fs = require('fs'); require(process.argv[2]);\n"
            "const data = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));\n"
            "const specs = JSON.parse(fs.readFileSync(process.argv[4], 'utf8'));\n"
            "process.stdout.write(JSON.stringify(specs.map(s => globalThis.SI01Builder.build(data, s))));\n",
            encoding="utf-8")
        done = subprocess.run([node, str(kit / "run.js"), str(js), str(kit / "data.json"), str(kit / "specs.json")],
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert done.returncode == 0, done.stderr[-400:]
        for spec, site_made in zip(specs, json.loads(done.stdout)):
            assert site_made == si01.build(dict(spec), data), (spec, site_made)

    # a prompt as any editor or Windows pipe saved it: Windows-1252, UTF-16 with no byte order mark, piped bytes
    text = f"SI-01 wears a golden crown instead of her cap. {chr(0x201C)}Stand down,{chr(0x201D)} caf{chr(0xE9)}."
    for name, raw in (("cp1252.txt", text.encode("cp1252")), ("utf16.txt", text.encode("utf-16-le"))):
        (kit / name).write_bytes(raw)
        got = _cli(kit, "check", str(kit / name))
        assert got.returncode == 1 and "[fix] A crown on her" in got.stdout, (name, got.stdout, got.stderr[-300:])
    for raw in (text.encode("cp1252"), text.encode("utf-16")):
        piped = subprocess.run([sys.executable, "-I", str(kit / "scripts" / "si01.py"), "check", "-"], input=raw,
                               capture_output=True, timeout=60)
        assert piped.returncode == 1 and b"[fix] A crown on her" in piped.stdout, (piped.stdout, piped.stderr[-300:])
    # not text, a missing file, and a picture with no si01kit beside the script: said plainly, exit 2
    (kit / "still.gif").write_bytes(b"GIF89a\x01\x00\x01\x00\x80\x00\x00\xff\xff\xff\x00\x00\x00!\xf9\x04\x01\x00"
                                    b"\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")
    got = _cli(kit, "check", str(kit / "still.gif"))
    assert got.returncode == 2 and "is not text" in got.stderr and ".webp" in got.stderr, (got.stdout, got.stderr)
    got = _cli(kit, "check", str(kit / "nowhere.txt"))  # the reason the system gives, after the name
    assert got.returncode == 2 and f"cannot read {str(kit / 'nowhere.txt')!r}: " in got.stderr, got.stderr
    (kit / "still.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    got = _cli(kit, "check", str(kit / "still.png"))
    assert got.returncode == 2 and "si01kit" in got.stderr and "Traceback" not in got.stderr, got.stderr

    # a finding that names a command says how to type it, once the rest of the kit is beside the script; --json and a
    # script on its own say nothing more than the findings
    asked = "SI-01 on a rooftop, cap off."
    alone = _cli(kit, "check", "-", stdin=asked).stdout
    assert "`si01.py character id`" in alone and "Type si01.py" not in alone, alone
    beside = kit / "scripts" / "si01kit"
    beside.mkdir()
    for name in ("__init__.py", "out.py"):
        (beside / name).write_bytes((Path(si01.__file__).resolve().parent / "si01kit" / name).read_bytes())
    try:
        got = _cli(kit, "check", "-", stdin=asked)
        last = got.stdout.rstrip().splitlines()[-1]
        assert got.returncode == 1 and got.stdout.startswith(alone.rstrip()), got.stdout
        assert last.startswith("(Type si01.py here as ") and last.endswith("si01.py.)") and "--film" not in last, last
        assert "Type si01.py" not in _cli(kit, "--json", "check", "-", stdin=asked).stdout
    finally:
        shutil.rmtree(beside)

    # find --her is a filter: no prompt without her comes in through the any-word fallback
    saved = {n: si01._cache.get(n) for n in ("prompts", "own")}
    si01._cache["prompts"] = {"prompts": [
        {"id": "x.s01", "film": "x", "kind": "still", "title": "On the pier", "prompt": "SI-01 on the pier at dawn."},
        {"id": "x.s02", "film": "x", "kind": "still", "title": "The roof", "prompt": "A roof at night, nobody on it."}]}
    si01._cache.pop("own", None)
    try:
        assert si01.find("roof", her=True)[0] == 0
        assert [p["id"] for p in si01.find("roof")[1]] == ["x.s02"]
        assert [p["id"] for p in si01.find("", her=True)[1]] == ["x.s01"]
    finally:
        for name, value in saved.items():
            if value is None:
                si01._cache.pop(name, None)
            else:
                si01._cache[name] = value

    # character wears: the lede on new outfits, when her data carries it
    saved_character = si01._cache["character"]
    si01._cache["character"] = dict(saved_character, looks_lede="A new outfit is a test lede.")
    try:
        assert "\nA new outfit is a test lede.\n" in si01.character_text("wears")
    finally:
        si01._cache["character"] = saved_character

    # build -h: every kind's own fields and choices
    for kind_id, kind in builder["kinds"].items():
        row = re.search(rf"^  {kind_id}\s+(.+(?:\n {{9}}.+)*)", si01.BUILD_FIELDS, re.M)
        assert row, kind_id
        for name in list(kind.get("text") or []) + list(kind.get("choices") or {}):
            assert re.search(rf"\b{name}\b", row.group(1)), (kind_id, name)


def run():
    import si01

    # 1. The development set and the same rules said other ways.
    for text, want in CATCH + CATCH_MORE:
        found = _fixes(si01, text)
        assert any(m.startswith(want) for m in found), f"missed ({want}): {text!r} gave {found}"
    for text in QUIET + QUIET_MORE:
        found = _fixes(si01, text)
        assert not found, f"false alarm: {text!r} gave {found}"

    # 1b. Glowing eyes: whose eyes they are, other words for the glow, other word orders; a question when it is
    # unclear; and the same "with" before her other features.
    for text in EYES:
        found = _fixes(si01, text)
        assert any(m.startswith("Her eyes glow.") for m in found), f"missed (her eyes glow): {text!r} gave {found}"
    assert any(m.startswith("The cap is off") for m in _fixes(si01, EYES[5])), "both of her breaks, not one"
    for text in EYES_NOT_HERS + EYES_SAID + WITH_QUIET:
        found = _fixes(si01, text)
        assert not found, f"false alarm: {text!r} gave {found}"
    for text in EYES_ASK:
        found = _fixes(si01, text)
        assert [m for m in found if m.startswith("Her eyes glow")] == [si01.ASK[si01._rule_eyes_glow]], (text, found)
    assert si01.ASK[si01._rule_eyes_glow].startswith("Her eyes glow? If these are her eyes"), si01.ASK
    for text, want in WITH_MORE:
        found = _fixes(si01, text)
        assert any(m.startswith(want) for m in found), f"missed ({want}): {text!r} gave {found}"
    for text, wants in ITEMS:
        found = _fixes(si01, text)
        assert all(any(m.startswith(want) for m in found) for want in wants), f"missed {wants}: {text!r} gave {found}"
    for text in ITEMS_QUIET:
        found = _fixes(si01, text)
        assert not found, f"false alarm: {text!r} gave {found}"

    character, builder, site = _kit_data(si01)
    saved = {n: si01._cache.get(n) for n in ("character", "builder", "site")}
    si01._cache.update({"character": character, "builder": builder, "site": site})
    kit = fixtures.workdir("check-words")
    try:
        # 2. Her own words: both ID blocks, every line to add, and `character id` as it prints.
        own = [b["text"] for b in character["id_block"]] + [x["text"] for x in character["lines"]]
        own.append(si01.character_text("id"))
        assert len(character["id_block"]) == 2, "her file has a full and a short ID block"
        for text in own:
            found = _fixes(si01, text)
            assert not found, f"her own words raise a fix: {text[:80]!r} gave {found}"
        # Her words with a bad line after them: the bad line is still read as hers.
        for block in character["id_block"]:
            found = _fixes(si01, block["text"] + "\n\nShe takes off her cap and holds it in her lap.")
            assert any(m.startswith("The cap is off") for m in found), found

        # 3. Every prompt the builder writes, alone and as `build` prints it (notes and checklist), with the kind
        # given and guessed.
        specs = _specs(builder)
        start = time.perf_counter()
        checked = 0
        for spec in specs:
            result = si01.build(dict(spec), builder)
            for text in (result["prompt"], si01.build_text(result)):
                for kind in (result["kind"], None):
                    found = _fixes(si01, text, kind)
                    checked += 1
                    assert not found, f"the builder's prompt for {spec} raises a fix: {found}"
        per_check = (time.perf_counter() - start) / checked
        assert len(specs) > 100 and checked == 4 * len(specs), (len(specs), checked)
        assert per_check < 0.05, f"the check is slow: {per_check * 1000:.1f} ms a prompt"

        # 4. The CLI, from a copy of the kit: id, id --short, character id and build piped into check.
        (kit / "scripts").mkdir()
        (kit / "data").mkdir()
        shutil.copy2(si01.__file__, kit / "scripts" / "si01.py")
        for name, data in (("character", character), ("builder", builder), ("site", site)):
            (kit / "data" / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        commands = [["id"], ["id", "--short"], ["character", "id"], ["build", "still"], ["build", "shot"],
                    ["build", "sung"]]
        for kind in ("still", "shot", "sung"):  # the last model and the last look of each kind, as options
            models = builder["kinds"].get(kind, {}).get("models") or []
            if len(models) > 1:
                commands.append(["build", kind, "--model", models[-1]["id"], "--look", builder["looks"][-1]["id"]])
        for args in commands:
            made = _cli(kit, *args)
            assert made.returncode == 0 and made.stdout.strip(), (args, made.returncode, made.stderr[-300:])
            checked_cli = _cli(kit, "check", "-", stdin=made.stdout)
            assert checked_cli.returncode == 0, (args, checked_cli.stdout, checked_cli.stderr[-300:])
            assert "[fix]" not in checked_cli.stdout, (args, checked_cli.stdout)
        # One bad line after her ID block, from a file and as JSON: exit 1 and both findings.
        prompt = kit / "bad.txt"
        prompt.write_text(_cli(kit, "id", "--short").stdout + "\nSI-01 wears a golden crown instead of her cap.\n",
                          encoding="utf-8")
        bad = _cli(kit, "check", str(prompt))
        assert bad.returncode == 1, (bad.returncode, bad.stdout, bad.stderr[-300:])
        assert "[fix] A crown on her" in bad.stdout and "[fix] The cap is off" in bad.stdout, bad.stdout
        as_json = _cli(kit, "check", "--json", str(prompt))
        levels = [f["level"] for f in json.loads(as_json.stdout)]
        assert as_json.returncode == 1 and levels.count("fix") == 2, (as_json.returncode, as_json.stdout)
        clean = _cli(kit, "check", "-", stdin="SI-01 stands on the pier, her cap on, the wind in her hair.")
        assert clean.returncode == 0 and "[fix]" not in clean.stdout, (clean.returncode, clean.stdout)
        glow = _cli(kit, "check", "-", stdin=EYES[0])  # the review's first sentence, and a question, as printed
        assert glow.returncode == 1 and "[fix] Her eyes glow. " in glow.stdout, (glow.returncode, glow.stdout)
        asked = _cli(kit, "check", "-", stdin=EYES_ASK[0])
        assert asked.returncode == 1 and "[fix] Her eyes glow? " in asked.stdout, (asked.returncode, asked.stdout)

        # 5. A sheet: a sheet of anyone or anything but her is never asked for her ID block or her lines; a sheet of
        # her is read like a still of her.
        sheets(si01, kit, builder)

        # 6. Odd input, both builders, the script on its own, find --her and build -h.
        odd_input(si01, kit, builder)
    finally:
        for name, value in saved.items():
            if value is None:
                si01._cache.pop(name, None)
            else:
                si01._cache[name] = value
        fixtures.cleanup(kit)
