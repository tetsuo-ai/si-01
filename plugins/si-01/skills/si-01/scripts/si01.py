#!/usr/bin/env python3
"""si01: SI-01's file from a terminal. Python 3.10 or newer, standard library only.

    si01.py id [--short]                 her ID block, to paste into a prompt
    si01.py character [PART]             her file: id, wears, drawn, regulation, breaks, rules, sheets
    si01.py build KIND [options]         write a prompt: KIND is still, shot, sung, sheet, edit, talk, voice, sfx
                                         or song (build -h lists the options)
    si01.py check FILE                   check a prompt you wrote against her file ("-" reads stdin), or a still,
                                         a take, a cut, a delivery file or a sound
    si01.py find WORDS... [filters]      search the prompts the films ran ("quote a phrase", --her for prompts of her)
    si01.py prompt ID                    one prompt in full
    si01.py films [SLUG] [--log]         the films, or one film with its production log
    si01.py manual [PAGE] [--section S]  the manual
    si01.py sheets                       her reference sheets in this kit

Making a film: have, key, hear, start, where, map, stems, slice, plan, shot, order, lock, make, hold, pick, cut,
words, deliver, fix, board and studio (si01.py COMMAND -h for each). Start with si01.py where, or open the
film in your browser with si01.py studio.

Add --json to any command for data instead of text.

Everything it prints comes from the data folder beside it, which is built from
the same files as the site. Her file, the prompts and the builder need no network; map --from elevenlabs
and make reach hosted models only with your own key, after your yes.
"""

from __future__ import annotations

import argparse
import os
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # leave no __pycache__ in the plugin folder
for _stream in (sys.stdin, sys.stdout):
    try:  # Windows pipes default to a code page that cannot write every character in the prompts
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
try:
    sys.stderr.reconfigure(errors="replace")
except (AttributeError, ValueError):
    pass

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:  # the production package sits beside this script (python -I leaves it off the path)
    sys.path.insert(0, str(HERE))
KIT = HERE.parent
DATA = Path(os.environ.get("SI01_DATA") or KIT / "data")  # SI01_DATA: tests in the source tree point at built data
SHEETS = KIT / "sheets" if (KIT / "sheets").is_dir() else DATA.parent / "sheets"

_cache: dict = {}
LOCAL_FILES = True  # False when serving over HTTP: answer with public addresses, never paths on this machine


def load(name: str):
    """One of the kit's data files: character, builder, prompts, films, manual, site, mcp."""
    if name not in _cache:
        path = DATA / f"{name}.json"
        if not path.exists():
            built = HERE.parent.parent / "plugins" / "si-01" / "skills" / "si-01" / "scripts" / "si01.py"
            if DATA == KIT / "data" and not DATA.is_dir() and built.is_file():  # a clone's source: no data of its own
                raise SystemExit(f"si01: this is the kit's source, with no data of its own ({path} is missing). Run the "
                                 f"built copy: {built}")
            raise SystemExit(f"si01: the kit is incomplete, {path} is missing")
        with path.open(encoding="utf-8") as fh:
            _cache[name] = json.load(fh)
    return _cache[name]


def site_url(path: str = "/") -> str:
    """The public address of a site path."""
    if path.startswith(("http://", "https://")):
        return path
    return load("site")["url"].rstrip("/") + "/" + path.lstrip("/")


def local_sheet(url: str) -> str:
    """A sheet's file in this kit when it is here, or its public address."""
    name = Path(url).stem
    if not LOCAL_FILES:
        return site_url(url)
    for ext in (".jpg", ".png", ".webp"):
        path = SHEETS / f"{name}{ext}"
        if path.exists():
            return str(path)
    return site_url(url)


# ----------------------------------------------------------------- builder
# A line-for-line port of the site's builder.js. The build compares the two. One option is the kit's own: her "no",
# for a shot she is not in, which only the kit's order cards send (validate() turns it away from a person). Such a
# prompt takes a choice's "plain" words and a form's "plain" lines, which say nothing of her; a form with no plain
# lines gives its own without the sentences about her.

def _find(items, ident):
    for item in items or []:
        if item.get("id") == ident:
            return item
    return None


def _clean(value) -> str:
    # The same spaces as builder.js: Python's \s and JavaScript's \s differ by U+FEFF, U+001C-U+001F and U+0085.
    return "" if value is None else re.sub(r"[\s\ufeff]+", " ", str(value)).strip()


def fill(line: str, values: dict):
    """Replace {name} with its value. None when any value is empty: the line is left out."""
    missing = False

    def swap(match):
        nonlocal missing
        value = values.get(match.group(1))
        if value is None or value == "":
            missing = True
            return ""
        return str(value)

    out = re.sub(r"\{(\w+)\}", swap, line)
    return None if missing else out


def shape_words(aspect) -> str:
    """A frame's shape in words: an app such as ChatGPT or Gemini takes the shape from the prompt and ignores a setting
    listed beside it. The same words as the kit's order cards (si01kit.order.shape_words) and the site's builder."""
    m = re.fullmatch(r"\s*([0-9]+(?:\.[0-9]+)?)\s*[:x/]\s*([0-9]+(?:\.[0-9]+)?)\s*", str(aspect or ""))
    if not m or not float(m.group(1)) or not float(m.group(2)):
        return ""
    r = float(m.group(1)) / float(m.group(2))
    if abs(r - 1) < 1e-6:
        return f"a square {aspect} picture, as wide as it is tall"
    if r > 1:
        return f"a {aspect} landscape picture, wider than it is tall"
    return f"a {aspect} portrait picture, taller than it is wide"


_ABOUT_HER = re.compile(r"\bsi-01|\b(?:she|her|hers|herself)\b", re.I)


def _not_hers(text: str) -> str:
    """A form's line without its sentences about her (a value such as {framing} is a sentence of its own)."""
    rows = [" ".join(s for s in re.split(r"(?<=[.!?}])\s+(?=[A-Z{])", row) if not _ABOUT_HER.search(s))
            for row in text.split("\n")]
    return "\n".join(r for r in rows if r.strip())


def pictures(attach: list) -> str:
    """The prompt's lines on the pictures that go with it: Image 1: what it shows and what to take from it."""
    return "\n".join(f"Image {n}: {a['use']}" for n, a in enumerate(attach, 1))


def build(spec: dict, data: dict | None = None) -> dict:
    """Write a prompt. spec holds kind and the choices and text for it; see `si01.py build -h`."""
    data = data or load("builder")
    spec = spec or {}
    kind_id = spec.get("kind") if spec.get("kind") in data["kinds"] else data["kind_order"][0]
    kind = data["kinds"][kind_id]
    model = _find(kind["models"], spec.get("model")) or kind["models"][0]
    without_her = str(spec.get("her") or "").lower() in ("no", "none", "false", "0")
    values: dict = {}
    length = model.get("length") or "full"

    for name, options in (kind.get("choices") or {}).items():
        picked = _find(options, spec.get(name)) or options[0]
        values[name] = (picked.get("plain") if without_her else picked.get("text")) or ""
        if without_her and name == "framing" and not _find(options, spec.get(name)):
            values[name] = ""  # no framing asked for: hers opens on a close-up, and a place needs no such line
        if picked.get("length") and not model.get("length"):
            length = picked["length"]

    look = _find(data["looks"], spec.get("look")) or data["looks"][0]
    style = _find(data["styles"], spec.get("style")) or data["styles"][0]
    short = length == "short"
    # A line of her file named after the style follows her description in that style (photographic).
    own = " " + data["lines"][style["id"]] if style["id"] in data["lines"] else ""
    values["who"] = (data["who"]["short"] if short else data["who"]["full"]) + own
    values["who_plain"] = (data["who"]["short_plain"] if short else data["who"]["full_plain"]) + own
    values["wardrobe"] = _clean(spec.get("wardrobe")) or (look["wardrobe_short"] if short else look["wardrobe"])
    values["style"] = style["text"]
    values["style_motion"] = style.get("motion") or ""
    values["lock"] = data["lines"]["lock"]
    values["lock_sheet"] = data["lines"].get("lock_sheet") or data["lines"]["lock"]

    for name in kind.get("text") or []:
        values[name] = _clean(spec.get(name))
    for name in kind.get("required") or []:
        if not values.get(name):
            values[name] = (kind.get("placeholders") or {}).get(name) or f"[{name}]"

    values["aspect"] = _clean(spec.get("aspect")) or (kind["aspects"][0] if kind.get("aspects") else "")
    values["shape"] = shape_words(values["aspect"]) if kind.get("aspects") else ""
    values["duration"] = _clean(spec.get("duration")) or (str(kind["durations"][0]) if kind.get("durations") else "")
    values["guard"] = kind.get("guard") or ""

    attach = []
    if model.get("attach") is not False and not without_her:
        attach = list(style.get("sheets") or [])
        if look.get("sheet"):
            attach.append(look["sheet"])
    # Every attached picture is named in the prompt, in the order it is attached: what it shows and what to take.
    values["pictures"] = pictures(attach)
    cited = [f"@Image{n}" for n in range(1, len(attach) + 1)]
    values["cited"] = (", ".join(cited[:-1]) + f" and {cited[-1]} are" if len(cited) > 1 else
                       f"{cited[0]} is" if cited else "")

    # A shot she is not in (its cast leaves her out): no ID block, nothing about her, and no sheet of hers attached.
    templates = model["lines"]
    if without_her:
        for name in ("who", "who_plain", "wardrobe", "lock", "lock_sheet"):
            values[name] = ""
        templates = model.get("plain")
        if not templates:
            templates = [t for t in map(_not_hers, model["lines"]) if t]
            at = next((i + 1 for i, t in enumerate(templates) if "{scene}" in t), len(templates))
            templates.insert(at, "Only the people the scene names are in the picture; where it names nobody, there are "
                                 "no people at all.")

    lines = []
    for template in templates:
        done = fill(template, values)
        if done is not None and done.strip():
            lines.append(done.strip())
    join = model.get("join")
    prompt = ("\n\n" if join is None else join).join(lines)

    params = {"model": model["name"]}
    if kind.get("aspects"):
        params["aspect"] = values["aspect"]
    if kind.get("durations"):
        params["duration"] = values["duration"]

    return {
        "prompt": prompt,
        "kind": kind_id,
        "model": model["name"],
        "params": params,
        "attach": attach,
        "checks": [x for x in list(kind.get("checks") or []) + list(model.get("checks") or [])
                   if not (without_her and _ABOUT_HER.search(x))],
        "notes": list(model.get("notes") or []),
        # what the app is told beside the prompt: a clip's length, where the prompt does not carry it
        "settings": [fill(kind["length_note"], values)] if kind.get("length_note") and not model.get("no_length")
        and "{duration}" not in " ".join(model["lines"]) else [],
    }


OPTIONS = ("model", "framing", "katana", "acting", "camera", "look", "style", "aspect", "duration")
TEXTS = ("scene", "action", "line", "light", "wardrobe")


def validate(spec: dict, data: dict | None = None) -> list[str]:
    """What is wrong with a build spec: an unknown kind, a value the kind does not offer, or an
    option that does not apply to it. An empty list means build() will use every value given."""
    data = data or load("builder")
    kind_id = spec.get("kind")
    if not isinstance(kind_id, str) or kind_id not in data["kinds"]:
        return [f"kind must be one of: {', '.join(data['kind_order'])}"]
    kind = data["kinds"][kind_id]
    choices = kind.get("choices") or {}
    errors = []
    for name in OPTIONS:
        value = spec.get(name)
        if value in (None, ""):
            continue
        if name == "model":
            allowed = [m["id"] for m in kind["models"]]
        elif name == "look":
            allowed = [x["id"] for x in data["looks"]]
        elif name == "style":
            allowed = [x["id"] for x in data["styles"]]
        elif name == "aspect":
            allowed = [str(a) for a in kind.get("aspects") or []]
        elif name == "duration":
            allowed = [str(d) for d in kind.get("durations") or []]
        else:
            allowed = [o["id"] for o in choices.get(name) or []]
        if not allowed:
            errors.append(f"{name} does not apply to a {kind_id} prompt")
        elif str(value) not in allowed:
            errors.append(f"{name} must be one of: {', '.join(allowed)} (not {value!r})")
    for name, options in choices.items():  # the kind's own choices (subject, area, cues...)
        value = spec.get(name)
        if name not in OPTIONS and value not in (None, "") and str(value) not in [o["id"] for o in options]:
            errors.append(f"{name} must be one of: {', '.join(o['id'] for o in options)} (not {value!r})")
    takes = set(kind.get("text") or []) | {"wardrobe"}
    for name, value in spec.items():
        if value in (None, "") or name in ("kind",) or name in OPTIONS or name in choices or name in takes:
            continue
        errors.append(f"{name} does not apply to a {kind_id} prompt; it takes: {', '.join(sorted(takes))}"
                      + (f"; choices: {', '.join(choices)}" if choices else ""))
    return errors


# ------------------------------------------------------------------- check
# A word check, read one clause at a time. A phrase from "What breaks her" counts only when its clause says it of
# her: not negated ("no wings", "her cap never comes off", "she refuses the crown"), not someone else's ("the
# eagle's wings", "a teenage boy", "his right hip"), and not a side of the picture ("the right side of the picture").
# Eyes belong to whoever has eyes: "a drone with glowing eyes" are the drone's, but in "SI-01 in her uniform, with
# glowing eyes" a uniform has none, so they are hers. When another being could have them, the eye rules ask.

from bisect import bisect_right as _bisect

_NEG = re.compile(r"\b(?:no|not(?! only)|never|without|nor|none|neither|nothing|nobody|nowhere|cannot|instead of|"
                  r"in place of|rather than|free of|refuses?|refused|refusing|declines?|declined|declining|rejects?|"
                  r"rejected|rejecting|turns? down|turned down|avoids?|avoided|avoiding)\b|n't\b")
# What ends a negation's reach: "no smirk, a wink" and "no crown, only her cap" leave the second part asserted.
_BREAK = re.compile(r"\b(?:but|yet|however|though|although|except|whereas|while|instead(?! of)|rather(?! than)|only|"
                    r"unlike|until|unless|because|then|that|whether)\b|[,(]\s*(?:and|or|so|just|but)\b|[,(]\s*(?:a|an|"
                    r"the|her|his|their|its|this|that|these|those|she|he|they|it|we|you|si-01|one|someone|everyone)\b")
_CLAUSE = re.compile(r"[.!?]+(?=\s|$|[\"')\]])|[;\n]|:(?=\s)")
_SENTENCE = re.compile(r"[.!?]+(?=\s|$|[\"')\]])|\n")
_HER = re.compile(r"\b(?:si-01|she|her|hers|herself)\b")
_WORD = re.compile(r"[a-z0-9]+(?:['-][a-z0-9]+)*")

_MALE = set("""he him his himself man men boy boys father dad son sons brother brothers grandfather grandpa uncle
husband boyfriend king prince emperor gentleman gentlemen monk monks priest priests fisherman fishermen policeman
policemen gunman gunmen cameraman waiter lord sir mr""".split())
_FEMALE = set("""woman women girl girls lady ladies mother mom mum daughter daughters sister sisters grandmother
grandma granny aunt wife girlfriend queen princess empress actress waitress nun nuns policewoman maid bride widow
niece heroine duchess hostess stewardess schoolgirl mrs ms miss madam""".split())
_SINGLE = set("""child kid baby toddler teen teenager person nurse doctor officer soldier guard pilot copilot co-pilot
driver passenger worker dockworker engineer scientist medic hunter stranger friend parent student teacher clerk vendor
merchant chef cook bartender customer shopper commuter pedestrian tourist traveller traveler sailor reporter
journalist photographer singer dancer musician actor artist painter writer poet refugee prisoner inmate patient
survivor victim agent detective captain general sergeant colonel lieutenant major commander admiral cadet recruit
veteran athlete runner swimmer player hacker programmer technician mechanic operator leader president senator minister
mayor official elder orphan beggar citizen villager resident neighbour neighbor rider cyclist skater surfer diver
climber hiker marine trooper ranger sheriff cop knight samurai warrior ninja assassin thief killer rebel protester
mercenary sniper bandit raider thug attacker enemy android doll janitor watchman boss bearer""".split())
_PEOPLE = _MALE | _FEMALE | _SINGLE | set("""they them themselves i someone somebody anyone anybody everyone everybody
others children kids babies toddlers teens teenagers persons people crowd crowds guards soldiers officers generals
agents pilots drivers passengers workers engineers scientists doctors nurses medics hunters strangers friends parents
families family couple citizens villagers residents neighbours neighbors students teachers clerks vendors merchants
customers commuters pedestrians tourists sailors crew mob audience spectators onlookers fan fans reporters journalists
photographers singers dancers musicians actors artists refugees prisoners inmates patients survivors victims enemies
attackers assassins thugs bandits raiders snipers mercenaries rebels protesters thieves cops detectives knights
warriors officials leaders operators technicians mechanics players athletes runners swimmers riders hackers elders
orphans veterans recruits cadets troopers marines worshippers followers robot robots drone drones androids machine
machines mech animal animals bird birds gull gulls seagull seagulls eagle eagles hawk hawks falcon crow crows raven
ravens owl owls pigeon pigeons dove doves angel angels demon demons devil monster monsters beast beasts creature
creatures dragon dragons cat cats dog dogs wolf wolves fox horse horses tiger lion snake bat bats butterfly
butterflies moth moths insect insects plane planes aircraft airplane jet jets airliner glider helicopter statue
statues dolls""".split())
# What follows an object "her" ("hands her a cup", "who built her watches") and not a possessive one ("her hair").
_OBJECT = re.compile(r"\s*(?:[,.;:!?)\"]|$|(?:a|an|the|this|that|these|those|some|to|from|with|at|in|on|by|for|as|and|"
                     r"or|but|"
                     r"up|down|out|off|away|back|again|now|then|there|here|into|onto|over|under|through|toward|towards|"
                     r"across|around|behind|before|after|close|closer|tight|tightly|gently|softly|slowly|quickly|too|"
                     r"also|"
                     r"still|so|if|when|while|because|until|once|goodbye|something|nothing|everything|anything|stands|"
                     r"watches|looks|smiles|waits|sits|walks|says|is|was|has|had|kneels|cries|weeps|speaks|cheers|nods|"
                     r"steps|turns|leaves|goes|comes|runs)\b)")
_VERBS = set("""stand sit wait look stare drawn shown seen painted rendered depicted born made dressed armed left
stood sat appear appears seem seems is are was were""".split())
_NEAR = set("near next of for toward towards around past beyond among between like than".split())
_PREPS = set("with in under beneath on at by from to into onto over behind beside before".split())
_CAMERA = {"camera", "lens", "viewer", "cinematographer", "pov", "we"}
_HERS = {"si-01", "si-01's", "she", "herself", "hers"}
# Whose eyes, hair or hands a phrase names. Beings with eyes that _PEOPLE leaves out ("a villain with glowing eyes"),
# and things with none ("SI-01 in her uniform, with glowing eyes": a uniform has no eyes, so the eyes are hers).
_EYED = set("""villain villains cyborg cyborgs alien aliens ghost ghosts spirit spirits phantom phantoms specter
specters spectre spectres wraith wraiths zombie zombies vampire vampires werewolf werewolves witch witches wizard
wizards sorcerer sorcerers goblin goblins troll trolls ogre ogres giant giants titan titans golem golems gargoyle
gargoyles sentinel sentinels automaton automatons automata droid droids bot bots mecha mechs intruder intruders invader
invaders predator predators stalker stalkers pirate pirates outlaw outlaws gangster gangsters cultist cultists spy
spies warlord warlords tyrant tyrants god gods goddess goddesses figure figures puppet puppets mannequin mannequins
scarecrow scarecrows skull skulls mask masks helmet helmets idol idols totem totems effigy effigies sculpture
sculptures bust busts figurine figurines toy toys teddy panther panthers leopard leopards jaguar jaguars lynx cougar
cougars cheetah cheetahs hyena hyenas jackal jackals coyote coyotes rat rats mouse mice spider spiders scorpion
scorpions serpent serpents cobra cobras viper vipers lizard lizards crocodile crocodiles alligator alligators shark
sharks octopus squid kraken fish deer stag stags elk moose bull bulls goat goats sheep cow cows boar boars rabbit
rabbits hare hares squirrel squirrels monkey monkeys ape apes gorilla gorillas elephant elephants kitten kittens puppy
puppies hound hounds raccoon raccoons bear bears lions tigers foxes snakes frog frogs toad toads""".split())
_THINGS = set("""uniform uniforms coat coats jacket jackets cap caps hat hats dress gown suit cloak cape scarf tie
collar sleeve sleeves glove gloves boot boots shoe shoes belt sash badge patch patches visor brim cord buttons coat-tail
clothes outfit hair bob bangs fringe face head hand hands arm arms forearm forearms shoulder shoulders leg legs knee
knees foot feet back skin cheek cheeks lips mouth chin jaw neck brow forehead freckles expression smile katana sword
blade sheath scabbard hilt gun pistol rifle crate box bag case book page letter map cup mug glass bottle lantern lamp
candle torch umbrella flower flowers apple note card screen screens monitor console terminal dashboard desk table
chair bench bed sofa counter wheel controls window windows door doors doorway gate wall walls floor ceiling room hall
hallway corridor stairs steps platform station hangar archive library lab office bar diner cafe kitchen street
streets alley road city town square plaza market pier dock harbour harbor port bridge deck cockpit cabin car train
ship boat truck bike motorcycle tower building skyline roof rooftop rooftops balcony ledge ruins tunnel cave field
forest desert beach shore sea ocean river lake mountain hill cliff park garden yard rain snow fog mist smoke steam
haze dust ash wind storm night day dusk dawn sunset sunrise twilight evening morning midnight noon dark darkness
shadow shadows light lights glow neon streetlight sunlight moonlight starlight spotlight backlight fire flames sky
clouds stars moon sun shot close-up closeup frame view angle profile scene background foreground camera
lens""".split())
_QUANT = set("each both all one most many some several few either neither none two three four five".split())
_DETS = set("a an the this that these those some any each every two three four five both twin her his its their my "
            "your our".split())
_POSS = {"her": None, "si-01's": "her", "his": "other", "its": "other", "their": "other", "my": "other",
         "your": "other", "our": "other"}
# Verbs whose object is the doer's own ("has glowing eyes", "turns glowing eyes to the lens"). After any other verb
# or a preposition the eyes are somebody's in the scene ("she sees glowing eyes in the dark").
_HAVE = set("""has have had having gets got grows grew develops developed sports sporting bearing features featuring
wears wearing keeps kept turns turned turning raises raised raising lifts lifted lifting lowers lowered lowering
narrows narrowed narrowing opens opened opening closes closed closing fixes fixed fixing rolls rolled widens widened
blinks blinked squints squinted casts trains trained levels levelled leveled""".split())
_SEE = set("""see sees saw seen seeing spot spots spotted spotting notice notices noticed noticing watch watches watched
watching meet meets met meeting face faces faced facing find finds found finding glimpse glimpses glimpsed catch
catches caught catching behold beholds fear fears feared avoid avoids avoided fight fights fought fighting follow
follows followed following track tracks tracked tracking study studies studied stare stares stared staring look looks
looked looking gaze gazes gazed gazing peer peers peered peering glance glances glanced eyeing draw draws drew drawn
drawing paint paints painted painting sketch sketches sketched carve carves carved imagine imagines imagined
remember remembers remembered""".split())
# A being these place somewhere ("behind her", "beside the drone", "in front of her") is not who the clause is about.
_AROUND = set("""behind beside besides near next around above below beyond past among amongst between toward towards
before after under beneath underneath over with alongside inside outside across against""".split())
_SIDES = set("front back side left right rear top bottom edge middle centre center".split())
_STOP = _PREPS | _NEAR | _SEE | _HAVE | _AROUND | set("""about along down off onto out through up upon within without
and or but nor yet so as than like whose who which is are was were be been being no not never""".split())
_PERSON = _MALE | _FEMALE | _SINGLE
_FACES = {"face", "faces", "head", "heads", "visage"}
_PLACE = set("in on inside through across along into onto above below beneath over under around from outside".split())
# Words that may sit between a doer and what it does: "SI-01 slowly gives a wink", "the guard, who smirks".
_FILL = set("""is are was were be been being now then also still just almost barely finally again softly slowly
quietly suddenly gently briefly faintly lightly openly a an the to starts start begins begin seems seem will would can
could may might does did do has have had keeps gives give flashes flash shoots throws cracks makes breaks into
out""".split())
# Capitalised words that are nobody's name, at the start of a sentence or inside one.
_COMMON = set("""the a an in on at to for from with without by of and but or nor no not never when whenever while as
if then now this that these those there here it its one two three four five six seven eight nine ten every each all
both some any she her hers he his him they their them we our you your i my me seen behind above below under over
around inside outside through across along between before after during until keep make show use add give put hold open
start end begin note do avoid render draw paint generate create let close wide medium full low high warm cold soft
hard light dark camera scene style image shot cut frame mad big little old new young good bad great real true final
first last next later meanwhile suddenly slowly gently quietly night day dawn dusk morning evening midnight noon rain
snow wind fog mist smoke fire water sky sun moon city street room hall window door table floor wall glass steel paper
gold golden navy chrome crimson red blue green black white grey gray silver pale deep bright faint thin thick long
short small large tiny huge ancient modern natural premium clean photographic cinematic dramatic slow fast quick
steady locked handheld static tracking aerial overhead extreme tight loose exactly only always also again just even
still yet so too very more most less least much many few several other another such what which who whose whom where
why how is are was were be been being has have had will would can could may might must shall should audio subject
vocal lyrics line verse chorus bridge intro outro hook take sheet board order card words master vertical teaser cap
eyes hair face build colours colors posing tears bulk worship wings crown harmless kneel push pull track orbit rise
character mission control record dial apollo eight lightning thunder shadow shadows darkness silence music sound dust
ash steam sparks rubble debris leaves petals waves flame flames sunlight moonlight neon rainbow everything something
anything somewhere above beneath nobody everybody somebody anybody everyone someone anyone none nothing either neither
confetti blood ice gravity traffic applause laughter static noise rust frost dew haze glow heat cold silence""".split())
_EMPHASIS = set("""never only one two three left right not no exactly always do does must all and the her she his you
are is was id hud usa us ai tv cctv led pov diy ok nasa fbi cia un eu uk nyc la am pm gps vhs crt dvd cd hd uhd hdr
rgb lcd oled cgi vfx sfx bgm sun moon none ever new old big top end off on up down out""".split())

class _Prompt:
    """A prompt split into clauses, with the tests the rules share."""

    def __init__(self, text: str):
        text = (text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
                .replace("\u00a0", " "))
        text = re.sub(r"[\u2010-\u2015\u2212]", "-", text)
        text = re.sub(r"\bSI[- ]?01\b", "SI-01", text, flags=re.I)
        self.text = text
        self.low = text.translate(_LOWER)
        self.cuts = [m.end() for m in _CLAUSE.finditer(self.low)]
        self.stops = [m.end() for m in _SENTENCE.finditer(self.low)]

    def _span(self, cuts: list, i: int) -> tuple[int, int]:
        k = _bisect(cuts, i)
        return (cuts[k - 1] if k else 0), (cuts[k] if k < len(cuts) else len(self.low))

    def clause(self, i: int) -> tuple[int, int]:
        return self._span(self.cuts, i)

    def sentence(self, i: int) -> tuple[int, int]:
        return self._span(self.stops, i)

    def negated(self, i: int) -> bool:
        """A negation earlier in the clause reaches this place: "no wings", "she never, in any frame, winks"."""
        start = self.clause(i)[0]
        cues = list(_NEG.finditer(self.low, start, i))
        if not cues:
            return False
        gap = self.low[cues[-1].end():i]
        return not _BREAK.search(gap) and len(_WORD.findall(gap)) <= 12

    def _name(self, s: int, e: int) -> bool:
        """The word at s:e is somebody's name: MAYA, or Maya inside a sentence."""
        word = self.text[s:e]
        if word.isupper() and len(word) >= 3 and word.isalpha():
            return word.lower() not in _EMPHASIS
        if not re.fullmatch(r"[A-Z][a-z]+", word) or word.lower() in _COMMON or word in _NOT_NAME:
            return False
        if re.search(r"[a-z0-9,]\s*$", self.text[self.clause(s)[0]:s]):
            return True
        if re.search(r"(?:s|tion|ness|ment|ity|ism|ing)$", word):
            return False  # "Sparks fly", "Darkness falls": a plural or a thing at the start of a sentence
        verb = re.match(r"'s\b|\s+(?:is|was|has|had|can|will|would|keeps|[a-z]+s|[a-z]+ed)\b", self.text[e:])
        return bool(verb) and word.lower() not in _FILL and word.lower() not in _PEOPLE

    def _class(self, w: re.Match) -> str | None:
        word = w.group(0)
        if word in ("si-01", "si-01's"):
            return "si01"
        if word in ("she", "her", "herself", "hers"):
            return "pron"
        base = word[:-2] if word.endswith("'s") else word
        if base == "second" and self.text[w.start()] == "S":
            return "name"
        for kind, words in (("male", _MALE), ("female", _FEMALE), ("single", _SINGLE), ("many", _PEOPLE)):
            if base in words:
                return kind
        return "name" if self._name(w.start(), w.start() + len(base)) else None

    def _subject(self, a: int, b: int) -> str | None:
        """Who the text a:b is about, from the first person it names: "her", "other", or None when it opens on a
        pronoun or a crowd (then the clauses before decide). "an officer's cap" names a thing, not a person; "a
        slim adult woman" right after "SI-01 (...):" is her."""
        for w in _WORD.finditer(self.low, a, b):
            kind = self._class(w)
            if kind == "si01":
                return "her"
            if kind == "pron":
                if w.group(0) == "she" or not self.low[a:w.start()].strip():
                    return None  # "she ..." or "Her wings ...": the clauses before say who
                continue  # an object or a later "her" ("beside her, soft, Maya's suit")
            if kind in ("male", "many"):
                return None
            if kind == "name":
                return "other"
            if kind in ("female", "single") and not w.group(0).endswith("'s"):
                if re.fullmatch(r"\s*(?:an?|one)\s+(?:[a-z-]+,?\s+){0,3}", self.low[a:w.start()]) and re.search(
                        r"\bsi-01\b[^.!?]*:\s*$", self.low[self.sentence(a)[0]:a]):
                    return "her"
                return "other"
        return None

    def ref(self, j: int) -> str:
        """Who a "she" or "her" at this place means: "her" (SI-01) or "other". The first person its clause names
        decides ("the girl ties her hair"); a clause that opens on a pronoun takes the clauses before it."""
        a = self.clause(j)[0]
        who = self._subject(a, j)
        if self.low.startswith("her", j) and _OBJECT.match(self.low, j + 3):
            if who == "her":
                return "other"  # "SI-01 hands her a cup": an object "her" is somebody else
            if who == "other":
                return "her"  # "the scientist who built her"
        for _ in range(8):
            if who is not None or a <= 0:
                break
            a2 = self.clause(a - 1)[0]
            who = self._subject(a2, a)
            a = a2
        return who or "her"

    def her(self, i: int) -> bool:
        """The clause around this place is about her: it names SI-01, or a "she" or "her" that means her."""
        a, b = self.clause(i)
        return any(m.group(0) == "si-01" or self.ref(m.start()) == "her" for m in _HER.finditer(self.low, a, b))

    def _doer(self, w: re.Match, last: bool) -> str | None:
        kind = self._class(w)
        if kind == "si01":
            return "her"
        if kind == "pron":
            return self.ref(w.start()) if (w.group(0) != "her" or last) else None
        if w.group(0) in _CAMERA:
            return "camera"
        return "other" if kind or w.group(0).endswith("'s") else None

    def actor(self, i: int, near: bool = False, cameras: bool = True) -> str | None:
        """Who does what is at this place: "her", "other", "camera" or None. A doer right before it counts
        ("the guard winks", "a man crying", "the child, who cries"); otherwise the clause's first doer does
        ("SI-01 hugs the child and cries"). An object "her" ("hands her a crate") is not a doer."""
        a = self.clause(i)[0]
        words = list(_WORD.finditer(self.low, a, i))
        first = _WORD.match(self.low, i)
        prep = bool(first) and first.group(0) in _PREPS
        for k in range(len(words) - 1, -1, -1):
            w = words[k]
            if k == len(words) - 1 and w.group(0) == "one" and not prep:
                return "other"
            if k == len(words) - 1 and w.group(0) == "her" and prep:
                break
            if w.group(0) in ("who", "that", "which"):
                return self._doer(words[k - 1], False) if k else None
            if re.search(r"[,;:(]|\b(?:and|or|but)\b", self.low[w.end():i]):
                break
            kind = self._doer(w, k == len(words) - 1)
            if kind == "camera" and not cameras:
                break  # "she gives the lens a sultry look": the lens does not pose
            if kind and k and words[k - 1].group(0) in _PREPS | _NEAR:
                break  # "the singer beside SI-01 holds a microphone": SI-01 is not the one who holds it
            if kind:
                return kind
            if w.group(0) not in _FILL:
                break
        if near:
            return None
        for k, w in enumerate(words):
            kind = self._doer(w, k == 0)
            if kind and (cameras or kind != "camera"):
                return kind
        return None

    def hers(self, i: int) -> bool:
        """What is at this place is done by her, or by nobody named in a clause about her."""
        who = self.actor(i, cameras=False)
        return who == "her" or (who is None and self.her(i))

    def owner(self, i: int) -> str | None:
        """Whose is the thing named at this place: "her", "other" or None. "her wings", "SI-01 with glowing eyes",
        "the eagle's wings", "a gull beats its wings", "a drone with red eyes", "the girl ties her hair"."""
        a = self.clause(i)[0]
        at = _WORD.match(self.low, i)
        if at and at.group(0) in ("her", "hers", "si-01's"):
            return "her" if at.group(0) == "si-01's" else self.ref(i)
        for w in reversed(list(_WORD.finditer(self.low, a, i))[-6:]):
            word = w.group(0)
            if word in ("her", "hers"):
                return self.ref(w.start())
            if word == "si-01's":
                return "her"
            if word in ("his", "their", "its", "my", "your", "our") or (word.endswith("'s") and word != "si-01's"):
                return "other"
            if word == "whose":
                prev = _WORD.findall(self.low[a:w.start()])[-1:]
                return "her" if prev and prev[0] in _HERS else "other"
            if word == "with":
                who = self.with_(w.start())
                return None if who == "ask" else who
            if word in ("a", "an", "the", "some", "this", "that", "these", "those", "any", "each", "both", "two", "of",
                        "in", "on", "at", "from", "to", "by", "and", "or") or word in _PEOPLE or word in _HERS:
                return None
        return None

    def being(self, w: re.Match) -> str | None:
        """Who the word names when it names someone or something with eyes: "her" (SI-01, or a she or her that
        means her), "other" (anyone or anything else with eyes) or None (a thing, a place, or nobody)."""
        word = w.group(0)
        if word in ("si-01", "si-01's", "herself", "hers"):
            return "her"
        if word in ("she", "her"):
            return self.ref(w.start())
        if word in ("he", "him", "his", "himself", "they", "them", "their", "themselves", "its", "itself"):
            return "other"
        base = word[:-2] if word.endswith("'s") else word
        if (base in _FEMALE or base in _SINGLE) and self._apposed(w.start()):
            return "her"  # "SI-01, a slim woman with ...", "SI-01 (as in her sheet): a slim adult woman ..."
        if base in _PEOPLE or base in _EYED or self._class(w) == "name":
            return "other"
        return None

    def _apposed(self, i: int) -> bool:
        """The woman or person named here is SI-01 herself: "SI-01, a slim woman", "SI-01 (...): a slim adult woman"."""
        a = self.clause(i)[0]
        before = self.low[a:i]
        return bool(re.search(r"\bsi-01,?\s+(?:a|an|the)\s+(?:[a-z-]+,?\s+){0,3}$", before) or (
            re.fullmatch(r"\s*(?:an?|one)\s+(?:[a-z-]+,?\s+){0,3}", before)
            and re.search(r"\bsi-01\b[^.!?]*:\s*$", self.low[self.sentence(a)[0]:a])))

    def _possessive(self, w: re.Match) -> bool:
        word = w.group(0)
        return word in ("his", "its", "their") or word.endswith("'s") or (
            word == "her" and not _OBJECT.match(self.low, w.end()))

    def _of(self, w: re.Match) -> str | None:
        """Whose a possessive word says ("her", "SI-01's", "his", "its", "the drone's"), or None if it is not one."""
        word = w.group(0)
        if word in _POSS:
            return _POSS[word] or self.ref(w.start())
        return "other" if word.endswith("'s") else None

    @staticmethod
    def _kind(w: re.Match) -> bool:
        """A person's word that names a kind of thing: "an officer's cap", "the pilot's seat"."""
        return w.group(0).endswith("'s") and w.group(0)[:-2] in _PERSON

    def _placed(self, words: list, k: int) -> bool:
        """The being at words[k] only says where something is: "behind her", "beside the drone", "in front of
        her". A possessive is never only that ("beside her desk")."""
        if self._possessive(words[k]):
            return False
        n = self._govk(words, k)
        if n < 0:
            return False
        gov = words[n].group(0)
        return gov in _AROUND or (gov == "of" and n > 0 and words[n - 1].group(0) in _SIDES)

    def _govk(self, words: list, k: int) -> int:
        """Where the word that governs the noun at words[k] is: the first word before it that is not a determiner
        or a modifier ("in the old market" gives "in"); -1 at the start of the clause or after a comma."""
        for n in range(k - 1, max(-1, k - 5), -1):
            if re.search(r"[,;:(]", self.low[words[n].end():words[n + 1].start()]):
                return -1
            word = words[n].group(0)
            if word in _DETS or word.endswith("'s"):
                continue
            if word in _STOP or self.being(words[n]):
                return n
        return -1

    def _gov(self, words: list, k: int) -> str | None:
        n = self._govk(words, k)
        return words[n].group(0) if n >= 0 else None

    def _poss(self, words: list, k: int) -> str | None:
        """Whose the thing at words[k] is by a possessive before it: "her face", "SI-01's face", "his helmet"."""
        for n in range(k - 1, max(-1, k - 4), -1):
            if re.search(r"[,;:(]", self.low[words[n].end():words[n + 1].start()]):
                return None
            who = self._of(words[n])
            if who:
                return who
            if words[n].group(0) in _DETS or words[n].group(0) in _STOP:
                return None
        return None

    def _lead(self, a: int, b: int) -> str | None:
        """Who a:b is about: its first being that is not only placed ("beside the drone") or a kind of thing ("an
        officer's cap")."""
        words = list(_WORD.finditer(self.low, a, b))
        for k, w in enumerate(words):
            who = self.being(w)
            if who and not self._kind(w) and not self._placed(words, k):
                return who
        return None

    def climb(self, i: int, j: int | None = None) -> str | None:
        """Who a phrase at i:j belongs to when its own words do not say: the one its clause is about. That is the
        first being named before it outside a phrase such as "beside the drone", or, for a phrase in front of every
        being, the first one after it ("With glowing eyes, SI-01 waits"). A clause that names nobody takes the rest of
        its sentence ("Glowing eyes, a black bob: SI-01"), then the clauses before. "ask" when another being stands
        between ("SI-01 faces a drone, eyes glowing")."""
        j = i if j is None else j
        a, b = self.clause(i)
        words = list(_WORD.finditer(self.low, a, b))
        before, after, placed = [], [], False
        for k, w in enumerate(words):
            if i <= w.start() < j or self._kind(w):
                continue
            who = self.being(w)
            if who and self._placed(words, k):
                placed = True
            elif who:
                (before if w.start() < i else after).append(who)
        if before:
            return "ask" if any(who != before[0] for who in before) else before[0]
        if after:
            return after[0]
        if placed:
            return None  # its only beings say where it is: "behind her, glowing eyes in the dark"
        sb = self.sentence(i)[1]
        if b < sb:
            who = self._lead(b, sb)
            if who:
                return who
        for _ in range(8):
            if a <= 0:
                break
            a2 = self.clause(a - 1)[0]
            who = self._lead(a2, a)
            if who:
                return who
            a = a2
        return None

    def with_(self, at: int) -> str | None:
        """Whose is what follows the "with" at this place: the being right before it ("a drone with glowing eyes"),
        the owner of the thing right before it ("her face with glowing eyes"), else the one the clause is about
        ("SI-01 in her uniform, with glowing eyes": a uniform has no eyes)."""
        a = self.clause(at)[0]
        words = list(_WORD.finditer(self.low, a, at))
        if not words or re.search(r"[,;:(]", self.low[words[-1].end():at]):
            return self.climb(at)  # "With glowing eyes, SI-01 waits", "SI-01 in her coat, with glowing eyes"
        k = len(words) - 1
        w = words[k]
        word = w.group(0)
        if word in _QUANT:  # "drones, each with a glowing red eye lens"
            for x in reversed(words[:k]):
                many = x.group(0) == "them" or (x.group(0).endswith("s") and not x.group(0).endswith("'s"))
                if many and self.being(x):
                    return self.being(x)
            return self.climb(at)
        who = self.being(w)
        if who and not (who == "other" and self._class(w) == "name" and self._gov(words, k) in _PLACE):
            return who  # "a drone with glowing eyes", "SI-01 with glowing eyes"; not a place ("in Berlin with")
        poss = self._poss(words, k)
        if poss:
            return poss
        if word in _FACES and re.search(r"\b(?:a|an|one|another|some)\s+(?:[a-z-]+\s+){0,2}$",
                                       self.low[words[max(0, k - 3)].start():w.start()]):
            return "other"  # "a face with glowing eyes" is somebody's
        if word in _THINGS or self._gov(words, k) in _PLACE:
            return self.climb(at)  # "in the rain with glowing eyes", "looks at the camera with glowing eyes"
        doer = self.actor(w.start(), near=True, cameras=False)
        if doer in ("her", "other"):
            return doer  # "SI-01 waits with glowing eyes"
        if word in _FILL or word in _VERBS or re.search(r"(?:s|ed|ing)$", word):
            return self.climb(at)  # a verb
        return "other"  # a noun the file does not know keeps what follows it: "a warlord with glowing eyes"

    def whose(self, i: int, j: int) -> str | None:
        """Whose are the eyes the word at i:j names: "her", "other", "ask" (another being is named and either could
        have them) or None (nobody's in particular). Their own words say first ("her eyes", "the drone's eyes", "the
        eyes of the drone"), then what stands before them: "with" (see with_), "has" or "turns" (whoever does it), a
        comma or the start of the clause (the one the clause is about), any other verb or a preposition (somebody
        in the scene: "she sees glowing eyes in the dark")."""
        a, b = self.clause(i)
        of = re.match(r"\s+of\s+", self.low[j:b])
        if of:
            for n, w in enumerate(_WORD.finditer(self.low, j + of.end(), b)):
                who = self.being(w)
                if who:
                    return who
                if n >= 3 or w.group(0) in _STOP:
                    break
        words = list(_WORD.finditer(self.low, a, i))
        k, mods, definite, new = len(words) - 1, 0, False, False
        while k >= 0:
            w = words[k]
            if re.search(r"[,;:(]", self.low[w.end():words[k + 1].start() if k + 1 < len(words) else i]):
                break
            word = w.group(0)
            owner = self._of(w)
            if owner:
                return owner
            if word in _DETS or (word == "of" and k and words[k - 1].group(0) in ("pair", "couple")):
                definite = definite or word in ("the", "this", "that", "these", "those")
                new = new or word not in ("the", "this", "that", "these", "those", "of")
            elif (self.being(w) or word in _STOP or mods >= 4
                  or (word.endswith("s") and not word.endswith(("ss", "ous", "us", "is")))):
                break
            else:
                mods += 1
            k -= 1
        start = words[k + 1].start() if k + 1 < len(words) else i  # where the eyes' noun phrase starts
        if k < 0 or re.search(r"[,;:(]", self.low[words[k].end():start]):
            # They open the clause or follow a comma. A new pair with someone named after it is nobody's in
            # particular; else they belong to the one the clause is about ("SI-01 at the window, eyes glowing").
            acts = not re.match(r"(?:\s+[a-z-]+){0,3}?\s*(?:[,.!?;:)]|$)", self.low[j:b])
            named = any(self.being(x) for x in _WORD.finditer(self.low, j, b))
            if named and not definite and (new or (k < 0 and acts)):
                return None  # "a pair of glowing eyes behind her", "Glowing eyes watch SI-01 from the dark"
            return self.climb(start, j)
        w = words[k]
        word = w.group(0)
        if word == "whose":
            return self.being(words[k - 1]) if k else None
        if word == "with":
            return self.with_(w.start())
        if word in ("and", "or"):
            for n in range(k - 1, max(-1, k - 9), -1):  # the "with" a list hangs from: "with a steel face and ..."
                if re.search(r"[,;:(]", self.low[words[n].end():words[n + 1].start()]):
                    break
                if words[n].group(0) == "with":  # "with its round head and two glowing eyes": the same owner
                    return self._of(words[n + 1]) or self.with_(words[n].start())
            return self.climb(start, j)
        if word in _HAVE:
            who = self.actor(w.start(), cameras=False)
            return who if who in ("her", "other") else self.climb(start, j)
        return self.being(w)  # "SI-01 glowing eyes" names her; after a verb or a preposition they are somebody's

    def eyed(self, i: int, j: int) -> str | None:
        """Whose is the "-eyed" word at i:j: the being it stands before ("a glowing-eyed drone", "glowing-eyed
        SI-01"), else the one its clause is about ("SI-01, glowing-eyed, waits")."""
        b = self.clause(i)[1]
        for n, w in enumerate(_WORD.finditer(self.low, j, b)):
            if n > 2 or re.search(r"[,;:(]", self.low[j:w.start()]):
                break
            who = self.being(w)
            if who:
                return who
            if w.group(0) in _STOP:
                break
        return self.climb(i, j)

    def asserted(self, pattern: re.Pattern, inner: bool = True):
        """Each match the prompt asserts: not negated before it or at a key word (a group named k...), and with no
        negation inside it when `inner` ("wears no gloves")."""
        for m in pattern.finditer(self.low):
            if self.negated(m.start()) or any(self.negated(m.start(g)) for g, v in m.groupdict().items()
                                               if v and g.startswith("k")):
                continue
            if inner and _NEG.search(m.group(0)):
                continue
            yield m

    def find(self, pattern: re.Pattern, keep=None, inner: bool = True) -> re.Match | None:
        """The first match the prompt asserts (see asserted) that passes keep()."""
        return next((m for m in self.asserted(pattern, inner) if keep is None or keep(m)), None)


_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


# The cap ---------------------------------------------------------------------------------------------------------
_CAPW = r"(?:cap|hat|headwear|headgear)"
_CAPNP = (r"(?:her|the|si-01's)\s+(?:(?:navy|officer's|peaked|uniform|service|black|gold|eagle|own|old|"
          r"regulation|visored|beloved)\s+){0,3}" + _CAPW + r"\b(?!'s|-)")
_CAP_GONE = re.compile(
    r"\bbare[- ]?head(?:ed)?\b|\bhatless\b|\bcap-?less\b|\b(?:head|hair)\s+(?:is\s+|left\s+)?(?:bare|uncovered)\b|"
    r"\buncovered\s+(?:head|hair)\b|\bno\s+(?:(?!other|different|second|extra|new|more|helmet)[a-z'-]+\s+)?" + _CAPW +
    r"\b(?!\s*(?:badge|cord|brim|visor|peak|eagle|band))"
    r"|\b(?:without|minus|sans|lacking|missing)\s+(?:(?:a|an|her|the|any)\s+)?(?:[a-z'-]+\s+)?" + _CAPW + r"\b"
    r"|\b(?:her|si-01's)\s+(?:[a-z'-]+\s+){0,2}?" + _CAPW + r"\s+(?:is|was|has\s+gone|is\s+now)\s+(?:gone|missing|"
    r"lost|absent|nowhere\s+to\s+be\s+seen)\b"
    r"|\b(?:instead\s+of|in\s+place\s+of|rather\s+than|replac(?:es|ed|ing)|swap(?:s|ped|ping)?|trad(?:es|ed|ing))\s+"
    + _CAPNP)
# Off her head: "takes off her cap", "lifts the cap from her head", "her cap falls off", "holds her cap".
_CAP_REMOVED = re.compile(
    r"\b(?:remov|doff|rais|lift|toss|throw|threw|fling|flung|hurl|wav|twirl|spin|spun|dangl|swing|swung|hug|clutch|"
    r"cradl|clasp|grasp|grip|hold|held|carr|fiddl|fidget|press|turn)\w*\s+(?:off\s+|with\s+|on\s+to\s+|onto\s+)?"
    + _CAPNP + r"(?!\s+(?:on|down|in place|firmly|tight|tightly|against the wind|to her head|low|lower|back)\b)"
    r"|\b(?:tak|took|pull|tug|whip|sweep|swept|knock|blow|blew|push|flick|eas|peel|slid|slip|yank|rip|tear|tore|"
    r"snatch|pluck|grab)\w*\s+(?:off\s+" + _CAPNP + r"|" + _CAPNP + r"\s+(?:off|away|from)\b)"
    r"|\b(?:wind|gust|breeze|storm|blast|gale|draught|downdraft|downwash)\b[^.;:]{0,25}?\b(?:take|takes|took|taking|"
    r"steal|steals|stole|carr(?:y|ies|ied|ying)|snatch\w*|lift(?:s|ed|ing)?|rip(?:s|ped|ping)?|tear(?:s|ing)?|tore|"
    r"whip(?:s|ped|ping)?|blow(?:s|ing)?|blew|knock(?:s|ed|ing)?|send(?:s|ing)?|sent|catch(?:es|ing)?|caught)\s+"
    r"(?:away\s+)?" + _CAPNP)
_CAP_OFF = re.compile(
    r"\b" + _CAPW + r"(?:\s+(?:is|was|has been|had been|now|already|comes?|came|coming|falls?|fell|falling|flies|flew|"
    r"flying|blows?|blew|blown|blowing|slips?|slipped|slipping|tumbles?|tumbled|tumbling|drops?|dropped|gets?|got|"
    r"knocked|swept|taken|pulled|lifted|ripped|torn|snatched)){0,3}\s+off\b"
    r"(?!\s+(?:the|a|an|his|its|their|this|that)\s+(?!head\b)[a-z]+)")
_CAP_PUT = re.compile(
    r"\b" + _CAPW + r"\b(?:\s+(?:is|was|has|had|have|been|now|sits|sat|lies|lay|rests|rested|resting|lying|sitting|"
    r"waits|"
    r"knocked|thrown|tossed|blown|swept|flung|dropped|fallen|fell|falls|tumbled|tumbles|rolled|rolls|rolling|lands|"
    r"landed|landing|hangs|hung|"
    r"hanging|stays|remains|stuck|tucked|held|wedged|folded|clamped|pinned|squeezed|balanced|placed|set|left|"
    r"forgotten|crushed|crumpled|clutched|pressed|dangling|dangles|upside\s+down|face\s+down|crown\s+down|brim\s+up|"
    r"brim\s+down)){0,3}\s+(?:in|under|on|upon|beside|by|at|against|"
    r"between|across|inside|into|onto|next to|near|over|from|to)\s+(?:(?:her|one|a|an|the|both|its|that|this)\s+)?"
    r"(?:[a-z'-]+\s+)?(?:hands?|lap|arms?|armpits?|elbow|knees?|side|hip|chest|heart|breast|table|counter|desk|floor|"
    r"ground|seat|chair|bench|bed|pillow|hook|peg|shelf|bar|dashboard|box|bag|pocket|fingers?|grip|fist|palm|wrist|"
    r"stand|rack|hatstand|mantel|altar|grave|coffin|sand|water|street|road|pavement|sidewalk|deck|rubble|snow|mud|"
    r"dirt|dust|feet|bowl|plate|tray|backseat|lectern|podium|railing|rail|post|bunk|crate|trunk|locker|drawer|"
    r"nightstand|stool|sofa|couch|armchair|step|steps|ledge|windowsill|sill|barrel|piano|dresser|cushion|grass|car|"
    r"hood|roof|bonnet|lap)\b"
    r"|\b(?:hands?|handed|handing|gives?|gave|given|giving|passes?|passed|returns?|returned|returning|brings?|brought|"
    r"tosses?|tossed|throws?|threw)\s+(?:si-01|her)\s+(?:back\s+)?(?:her|the)\s+(?:[a-z'-]+\s+){0,2}?" + _CAPW + r"\b"
    r"|\b(?:sets?|setting|puts?|putting|lays?|laid|laying|places?|placed|placing|drops?|dropped|dropping|hangs?|hung|"
    r"hanging|leaves?|left|leaving|hands?|handed|handing|gives?|gave|given|passes?|passed|tucks?|tucked|tucking)\s+"
    + _CAPNP + r"\s+(?:down|aside|away|on\s+(?:a|an|the)\b|onto|in|into|under|beside|by|next\s+to|to|over|back\s+on|"
               r"on)\b")
_HEADWEAR = re.compile(
    r"\b(?:wears?|wearing|wore|worn|dons?|donned|donning|puts?\s+on|putting\s+on|has\s+on|sports?|sporting|in|under|"
    r"beneath)\s+(?:a|an|the|her)?\s*(?:[a-z'-]+\s+){0,2}?(?P<k>helmet|beanie|beret|hood|bandanna|bandana|headscarf|"
    r"head\s?scarf|hijab|turban|bonnet|fedora|stetson|cowboy\s+hat|top\s+hat|sun\s?hat|straw\s+hat|baseball\s+cap|"
    r"ball\s+cap|trucker\s+cap|bucket\s+hat|balaclava|hard\s?hat|beanie|kerchief|toque|cloche|tricorn|bicorne|kepi|"
    r"garrison\s+cap|ushanka|witch's\s+hat|party\s+hat|santa\s+hat)\b"
    r"|\b(?:her|the)\s+hood\s+(?:is\s+)?(?:up|raised|pulled up|drawn up)\b|\bwith\s+(?:her|the)\s+hood\s+up\b")
_CAP_KEPT = re.compile(
    r"\b(?:wear|wears|wearing|wore|worn|has|have|having|had|keeps?|keeping|kept|in|under|beneath|sporting|sports|"
    r"dons?|donned)\s+(?:on\s+)?(?:(?:a|any)\s+(?:[a-z'-]+\s+)?" + _CAPW + r"\b|" + _CAPNP + r")" + r"(?!\s+(?:off|"
    r"in\s+her|under\s+her|backwards|askew|tilted|at\s+an))"
    r"|" + _CAPNP + r"\s+(?:is|stays|remains|sits|rests|stay|remain|sit|rest)\s+(?:on|in\s+place|firmly\s+on)\b")
_CAP_NOT_ON = re.compile(_CAPNP + r"\s+(?:is|was|stays|remains)\s+(?:not|no\s+longer|never)\s+(?:on|in\s+place)\b"
                         r"|\b(?:her|the)\s+head\s+(?:is\s+)?(?:not|no\s+longer)\s+covered\b")


def _cap_mine(p, m, worn: bool = False, some: bool = False) -> bool:
    """The cap is hers: not "his cap", "the bottle's cap", "a lens cap"; "the cap" only when she has it."""
    d = re.search(r"\b(her|the|si-01's)\s+(?:[a-z'-]+\s+){0,3}?" + _CAPW + r"\b", m.group(0))
    det = d.group(1) if d else None
    word = re.search(r"\b" + _CAPW + r"\b", m.group(0))
    at = m.start() + (word.start() if word else 0)
    whose = re.search(r"\bher\s+(?:[a-z'-]+\s+){0,3}$", p.low[max(0, at - 40):at]) if word else None
    if whose and p.ref(max(0, at - 40) + whose.start()) == "other":
        return False  # "Maya holds her cap while SI-01 waits": that "her" is Maya
    before = _WORD.findall(re.split(r"[,(]", p.low[max(p.clause(at)[0], at - 30):at])[-1])[-2:] if word else []
    if "her" in before or "si-01's" in before:
        before = []  # "her officer's cap" is hers
    if any(w in ("his", "their", "its", "my", "your", "bottle", "lens", "pen", "jar", "ice", "knee", "toe", "baseball")
           or (w in ("a", "an") and not some) or (w.endswith("'s") and w != "si-01's") for w in before):
        return False
    if worn and re.search(r"\b(?:in|wearing|under|beneath)\s+(?:her|the|si-01's)\s+(?:[a-z'-]+\s+){0,3}$",
                          p.low[max(0, at - 40):at]):
        return False  # "SI-01 in her cap sits across the table": the verb is hers, not the cap's
    if worn and re.search(r"\bfrom\s+(?:the\s+(?:top|brim|peak|crown)\s+of\s+)?(?:her|the|si-01's)\s+"
                          r"(?:[a-z'-]+\s+){0,2}$", p.low[max(0, at - 60):at]):
        return False  # "framed from her cap to her knees", "from the top of her cap to her chest"
    if det == "the" and p.actor(m.start()) == "other":
        return False
    return p.her(m.start()) or det in ("her", "si-01's")


def _rule_cap(p) -> bool:
    keep = lambda m: _cap_mine(p, m)  # noqa: E731

    def gone(m):
        if not p.her(m.start()):
            return False
        if re.match(r"(?:without|minus|sans|lacking|missing)\s+(?:a|an|any)\s", m.group(0)):
            return p.with_(m.start()) == "her"  # "SI-01 without a cap", not "a man without a cap"
        return keep(m)
    if p.find(_CAP_GONE, gone, inner=False):
        return True
    worn = lambda m: _cap_mine(p, m, worn=True)  # noqa: E731
    if (p.find(_CAP_REMOVED, keep) or p.find(_CAP_OFF, worn) or p.find(_CAP_PUT, worn)
            or p.find(_CAP_NOT_ON, keep, inner=False)):
        return True
    if p.find(_HEADWEAR, lambda m: p.hers(m.start())):
        return True
    # Said the other way round: "she isn't wearing her cap", "she never keeps her cap on".
    for m in _CAP_KEPT.finditer(p.low):
        if p.negated(m.start()) and _cap_mine(p, m, some=True) and p.hers(m.start()):
            return True
    return False


# The eyes --------------------------------------------------------------------------------------------------------
_EYE = r"(?:eyes?|irises|iris|irides|pupils?|gaze)"
_EYE_MOD = (r"(?:(?:bright|brightly|deep|dark|blood|blood-red|red|crimson|scarlet|ruby|garnet|neon|hot|fiery|electric|"
            r"eerie|menacing|piercing|soft|softly|faint|faintly|pale|intense|intensely|vivid|vibrant|brilliant|"
            r"unnatural|unnaturally|cold|twin|two|both|large|wide|big|cybernetic|robotic|artificial|synthetic|human|"
            r"sharp|calm|steady|cherry|wine|rose|pink|amber|golden|gold)[\s-]+){0,4}")
_GLOW_ADJ = (r"(?:glow(?:ing|ed|y)?|glow-in-the-dark|luminous|luminescent|bioluminescent|incandescent|phosphorescent|"
             r"fluorescent|radiant|lit-up|light-up|light-emitting|led|neon-lit|red-lit|crimson-lit|laser|lambent|"
             r"burning|blazing|flaming|fiery|flashing|pulsing|pulsating|lamp-like|lantern-like|ember-like|led-lit|"
             r"backlit|self-lit)")
_GLOW_PRED = (r"(?:glow(?:s|ed|ing)?|aglow|ablaze|alight|aflame|afire|luminous|luminescent|incandescent|radiant|"
              r"blaz(?:e|es|ed|ing)|burn(?:s|ed|ing)?\s+(?:bright|brightly|red|crimson|scarlet|with|like|hot|through|"
              r"in)|flar(?:e|es|ed|ing)|flash(?:es|ed|ing)?\s+(?:red|crimson|bright|with\s+light)|"
              r"puls(?:e|es|ed|ing)\s+(?:red|crimson|with\s+light|bright)|light(?:s|ed)?\s+up|lit\s+(?:up|red|crimson|"
              r"from\s+(?:within|inside|behind)|like|with\s+(?:an?\s+)?(?:inner|red|crimson|internal)\s+light)|"
              r"gleam(?:s|ed|ing)?\s+(?:red|crimson|bright|like)|glint(?:s|ed|ing)?\s+(?:red|crimson)|"
              r"flicker(?:s|ed|ing)?\s+(?:red|crimson|with)|(?:are\s+)?(?:filled\s+|lit\s+)?with\s+(?:an?\s+)?(?:inner|"
              r"internal|red|crimson|eerie)\s+(?:red\s+|crimson\s+)?(?:light|glow|fire)|"
              r"ignit(?:e|es|ed|ing)|radiat(?:e|es|ed|ing)\s+(?:light|red|crimson)|emit(?:s|ted|ting)?|"
              r"shin(?:e|es|ing)\s+(?:bright|brightly|red|crimson|with\s+(?:an?\s+)?(?:(?:inner|red|crimson|"
              r"bright|eerie|soft)\s+){0,2}light|through|in\s+the\s+dark|like|out)|shone\s+(?:red|bright|through)|"
              r"turn(?:s|ed)?\s+(?:into\s+)?(?:glowing|luminous|neon|to\s+fire)|(?:are|look|looks|seem|seems)\s+like\s+"
              r"(?:embers|lasers|lamps|lanterns|coals|headlights|lights|leds|neon|fire)|"
              r"(?:giv(?:e|es|ing)|gave|cast(?:s|ing)?|throw(?:s|ing)?|threw|spill(?:s|ed|ing)?|send(?:s|ing)?|sent)\s+"
              r"(?:off\s+|out\s+)?(?:an?\s+)?(?:(?!(?:at|in|on|to|toward|towards|into|from|by|of|under|over|through)\b)"
              r"[a-z-]+\s+){0,2}?(?:glow|light|radiance|beams?)\b|"
              r"beam(?:s|ed|ing)?\s+(?:red|crimson|bright|light|out)\b|lighting\s+up)")
_EYE_GLOW = re.compile(
    r"\b" + _GLOW_ADJ + r"-eyed\b"
    r"|\b" + _GLOW_ADJ + r"[\s-]+" + _EYE_MOD + _EYE + r"\b|\b(?:red|crimson|scarlet)-glowing\s+" + _EYE + r"\b"
    r"|\b" + _EYE + r"\b(?:\s*,)?(?:\s+(?:that|which))?(?:\s+(?:are|is|were|was|now|still|both|all|each|softly|faintly|"
    r"suddenly|slowly|brightly|already|just|briefly|then|begin\s+to|began\s+to|start\s+to|started\s+to|seem\s+to|"
    r"seemed\s+to|appear\s+to|begin|begins|start|starts|can|could|will|would|may|might))*\s+(?P<k>" + _GLOW_PRED + r")"
    r"|\b(?:light|beams?|rays?|lasers?|fire|flames?|sparks?|glow|red\s+light|crimson\s+light)\s+(?:of\s+light\s+)?"
    r"(?:pours?|pouring|streams?|streaming|spills?|spilling|shines?|shining|shoots?|shooting|blazes?|bursts?|flares?|"
    r"comes?|coming|radiates?|radiating|emanates?|emanating|leaks?|leaking|glows?|glowing)\s+(?:out\s+)?(?:from|of|"
    r"out\s+of)\s+(?:her|si-01's)\s+(?:[a-z-]+\s+)?eyes?\b"
    r"|\beyes?\b\s+(?:are|become|becomes|turn\s+into|turns\s+into|like)\s+(?:two\s+)?(?:[a-z-]+\s+)?(?:points|"
    r"pinpricks|"
    r"pools|dots|orbs|beams|coals|embers|lamps|lanterns|headlights|sparks)\s+of\s+(?:[a-z-]+\s+)?(?:light|fire|flame|"
    r"red|crimson)\b"
    r"|\b(?:glow|light|fire|flame|blaze|radiance)\s+(?:fills?|floods?|spreads?\s+(?:through|across|into)|kindles?\s+in|"
    r"burns?\s+in|blooms?\s+in|wells?\s+up\s+in)\s+(?:her|si-01's)\s+(?:[a-z-]+\s+)?eyes\b"
    r"|\b(?:two|twin)\s+(?:red|crimson|glowing)\s+(?:pinpoints?|points|dots|lights|sparks)\b|\b(?:pinpoints?|points?|"
    r"dots?|sparks?)\s+of\s+(?:red\s+|crimson\s+)?light\b[^.;:]{0,40}?\b(?:under|beneath)\s+(?:the|her)\s+(?:visor|cap|"
    r"brim|peak)\b"
    r"|\beyes\b[^.;:]{0,30}?\blike\s+(?:two\s+)?(?:[a-z-]+\s+)?(?:lasers|lamps|lanterns|headlights|embers|hot\s+coals|"
    r"coals|leds|neon|beacons|torches|searchlights|spotlights|rubies\s+lit|fire|stoplights|taillights)\b"
    r"|\beyes\b[^.;:]{0,40}?\band\s+(?:they\s+)?(?:start|starts|started|begin|begins|began)\s+to\s+(?:glow|blaze|"
    r"burn|shine)\b"
    r"|\beyes\b[^.;:,]{0,30}?\band\s+(?:glow|blaze|flare|ignite|light\s+up)\b(?!\s+of\b)"
    r"|\beyes\b[^.;:]{0,40}?(?:\b(?:and|as)|[,;:])\s+they\s+(?:begin\s+to\s+|start\s+to\s+|now\s+|suddenly\s+)?"
    r"(?:glow|blaze|burn|flare|light\s+up|ignite)\b"
    r"|\b(?:glow|blaze|(?:red|crimson|scarlet)\s+(?:light|glow|fire)(?:\s+(?:glows?|glowing|burns?|burning|shines?|"
    r"shining|flickers?|flickering|blazes?|blazing|dances?|dancing|pulses?|pulsing))?)"
    r"\s+(?:in|behind|within)\s+(?:her|si-01's)\s+(?:[a-z-]+\s+)?eyes\b"
    r"|\blaser\s+(?:beams?\s+)?(?:from|out\s+of)\s+her\s+eyes\b")
_EYE_HID = re.compile(
    r"\b" + _EYE + r",?\s+(?:are\s+|is\s+|stay\s+|stays\s+|remain\s+|remains\s+|left\s+)?(?:[a-z-]+\s+)?(?P<k>lost|"
    r"hidden|hid|swallowed|buried|sunk|drowned|obscured|shadowed|shaded|masked|veiled|concealed|invisible|unseen|"
    r"in\s+(?:deep\s+|dark\s+|the\s+|heavy\s+)?shadows?|in\s+darkness)\b"
    r"|\b(?:visor|brim|peak|cap|shadow|shade)(?:'s\s+shadow)?\s+(?:[a-z]+\s+)?(?P<k2>hides?|hid|hiding|covers?|"
    r"covering|shades?|shading|obscures?|obscuring|swallows?|swallowing|conceals?|masks?|blocks?|darkens?|shadows?|"
    r"falls?\s+(?:across|over)|fell\s+(?:across|over)|cuts?\s+across)\s+(?:her|si-01's)\s+(?:[a-z-]+\s+)?eyes\b"
    r"|\b(?:pull|tug|tip|push|draw|slant|lower)\w*\s+(?:her|the)\s+(?:[a-z'-]+\s+)?(?:cap|visor|brim|"
    r"peak)\s+(?:[a-z]+\s+)?(?:low|down)\s+(?:over|across|to)\s+(?:her\s+)?eyes\b"
    r"|\b(?:cap|visor|brim|peak)\s+(?:is\s+)?(?:pulled|tugged|tipped|drawn|pushed|low|down)\s+(?:low\s+|down\s+)?"
    r"(?:over|across)\s+(?:her\s+)?eyes\b"
    r"|\b(?:wears?|wearing|in|with|puts?\s+on|dons?|sporting)\s+(?:a\s+pair\s+of\s+)?(?:[a-z-]+\s+)?(?P<k3>sunglasses|"
    r"dark\s+glasses|goggles|blindfold|mirrored\s+visor)\b")
_EYE_SEEN = re.compile(r"\b(?:her|si-01's)\s+(?:[a-z-]+\s+)?eyes\s+(?:are|stay|remain|stays|remains)?\s*(?:clearly\s+|"
                       r"fully\s+|plainly\s+|always\s+)?(?:visible|seen|readable|in\s+view)\b"
                       r"|\b(?:see|show|shows|showing|read)\s+(?:her|si-01's)\s+(?:[a-z-]+\s+)?eyes\b")
_COLOUR = (r"(?:blue|green|brown|hazel|grey|gray|amber|golden|gold|golden-amber|yellow|violet|purple|silver|white|"
           r"teal|turquoise|emerald|sapphire|honey|cyan|orange|lilac|lavender|aqua|azure|cobalt|ice-blue|icy|"
           r"steel-blue|sky-blue|pale-blue|chestnut|copper|bronze)")
_EYE_COLOUR = re.compile(
    r"\b" + _COLOUR + r"(?:[- ](?:blue|green|brown|grey|gray|amber|gold|golden|yellow|violet|purple|silver))?\s+"
    r"(?:(?:human|cat|cat-like|almond|bright|clear|soft|calm|steady|piercing|wide|large|big|deep|pale)\s+)?"
    r"(?:eyes|eye|irises|iris)\b(?!\s+(?:shadow|liner|shadows|makeup|make-up))"
    r"|\b" + _COLOUR + r"-eyed\b|\bheterochromi\w*|\bodd-eyed\b|\bmismatched\s+eyes\b"
    r"|\b(?:her|si-01's)\s+(?:[a-z-]+\s+)?(?:eyes|irises)\s+(?:are|turn|turned|turns|go|went|become|becomes|became|"
    r"shift|shifts|shifted|change|changes|changed|fade|fades|faded)\s+(?:to\s+|into\s+)?(?:a\s+)?(?:[a-z-]+\s+)?"
    + _COLOUR + r"\b(?!\s+(?:light|glow|sky|screen|neon|lamp|reflection|reflections|tint|hue))")


def _eyes_hers(p, m) -> bool:
    """A match that names no eye ("two red pinpoints under her visor", "sunglasses"): hers when its clause is."""
    if not p.her(m.start()) and p.owner(m.start()) != "her":
        return False
    own = p.owner(m.start())
    if own == "other":
        return False
    return p.actor(m.start()) != "other" or own == "her"


_EYE_AT = re.compile(r"\b" + _EYE + r"\b")


def _eyes_whose(p, m) -> str | None:
    """Whose eyes the match names: "her", "other", "ask" or None (see _Prompt.whose)."""
    eye = _EYE_AT.search(p.low, m.start(), m.end())
    if eye:
        return p.whose(eye.start(), eye.end())
    eyed = re.search(r"[a-z-]+-eyed\b", m.group(0))
    if eyed:
        return p.eyed(m.start() + eyed.start(), m.start() + eyed.end())
    return "her" if _eyes_hers(p, m) else None


def _eyes_said(p, pattern: re.Pattern, keep=None) -> bool | str:
    """True when the prompt says this of her eyes, "ask" when it may (another being is named), else False."""
    asked = False
    for m in p.asserted(pattern):
        if keep is not None and not keep(m):
            continue
        who = _eyes_whose(p, m)
        if who == "her":
            return True
        asked = asked or who == "ask"
    return "ask" if asked else False


def _rule_eyes_glow(p) -> bool | str:
    return _eyes_said(p, _EYE_GLOW)


def _rule_eyes_hidden(p) -> bool | str:
    said = _eyes_said(p, _EYE_HID, lambda m: m.group("k3") is None or p.hers(m.start()))
    if said is True or any(p.negated(m.start()) and p.her(m.start()) for m in _EYE_SEEN.finditer(p.low)):
        return True
    return said


def _rule_eye_colour(p) -> bool | str:
    return _eyes_said(p, _EYE_COLOUR)


# Wings -----------------------------------------------------------------------------------------------------------
_WING_NOT = (r"badge|cap|collar|insignia|patch|patches|lapel|pin|brooch|medal|emblem|crest|buckle|ring|necklace|"
             r"pendant|liner|eyeliner|tattoo|helmet")
_WINGS = re.compile(
    r"\b(?:her|si-01's)\s+(?:[a-z-]+\s+){0,3}?(?P<k>wings)\b(?!\s+of\b)"
    r"|\b(?P<k2>wings?)\b(?!\s+of\s+(?!light|fire|flame|flames|feathers|steel|glass|smoke|energy|data|shadow|gold|"
    r"silver|metal|ice|crystal|lightning|plasma|code|paper)\b)[^,.;:]{0,25}?\b(?:(?:on|behind|from|out\s+of|"
    r"sprouting\s+from|growing\s+from|attached\s+to|across|over|around|at)\s+(?:her|si-01)\b(?!\s*(?:'s\s+)?(?:"
    + _WING_NOT + r")\b)|to\s+(?:her|si-01's)\s+(?:back|shoulders|shoulder\s+blades|spine)\b)"
    r"|\b(?:has|have|had|grows?|grew|sprouts?|sprouted|spreads?|spread|unfurls?|unfurled|opens?|opened|folds?|folded|"
    r"flaps?|flapped|beats?|stretches|stretched|with|wears?|wearing|gets?|got|gains?|gained|earns?|earned)\s+"
    r"(?:a\s+pair\s+of\s+|her\s+|two\s+|the\s+|great\s+|huge\s+)?(?:[a-z-]+,?\s+){0,5}?(?P<k3>wings)\b"
    r"|\b(?:behind|from|on|at|over)\s+(?:her|si-01)\b(?:'s\s+(?:back|"
    r"shoulders))?,?\s+(?:[a-z-]+\s+){0,5}?(?P<k4>wings)\b"
    r"|\b(?:on|upon|riding|borne\s+on|carried\s+on|carried\s+by)\s+(?:[a-z-]+\s+){0,2}?(?P<k5>wings)\b"
    r"|\b(?:give|gives|gave|giving|add|adds|added|adding|attach|attaches|attached)\s+(?:si-01|"
    r"her)\s+(?:a\s+pair\s+of\s+|"
    r"two\s+|some\s+)?(?:[a-z-]+\s+){0,2}?(?P<k6>wings)\b|\badd(?:s|ed|ing)?\s+(?:a\s+pair\s+of\s+|"
    r"two\s+)?(?:[a-z-]+\s+){0,2}?(?P<k7>wings)\s+(?:to|on)\s+(?:her|si-01)\b"
    r"|\bwinged\s+(?:si-01|her\b|woman|girl|officer)|\b(?:si-01|she),?\s+(?:is\s+)?winged\b"
    r"|\b(?:wing-shaped|wing-like|winglike)\b")


_FLIERS = re.compile(r"\b(?:birds?|gulls?|seagulls?|eagles?|hawks?|falcons?|crows?|ravens?|owls?|pigeons?|doves?|"
                     r"swans?|"
                     r"geese|butterfl(?:y|ies)|moths?|insects?|bats?|dragons?|angels?|fairies|fairy|cranes?|planes?|"
                     r"aircraft|airplanes?|jets?|fighters?|bombers?|spitfires?|airliners?|gliders?|drones?|"
                     r"the\s+second)\b")


def _wings_hers(p, m) -> bool:
    a, b = p.clause(m.start())
    text = m.group(0)
    own = p.owner(m.start())
    if own == "other":
        return False
    at = m.start() + text.find("wing")
    if own != "her" and any(not re.fullmatch(r"\s*", p.low[f.end():at]) for f in _FLIERS.finditer(p.low, a, b)):
        return False  # a bird's, a plane's or the Second's wings; "angel wings" on her still count
    at = m.start() + text.find("wing")
    before = _WORD.findall(p.low[a:at])[-3:]
    if any(w.endswith("'s") and w != "si-01's" for w in before) or (before and before[-1] in ("its", "his", "their")):
        return False
    if re.match(r"(?:has|have|had|grows?|grew|sprouts?|sprouted|spreads?|spread|unfurl|open|fold|flap|beat|stretch|"
                r"with|wear|get|got|gain|earn|on\b|upon|riding|borne|carried|give|gave|add|attach)", text):
        return p.hers(m.start())
    if "wing-shaped" in text or "wing-like" in text or "winglike" in text:
        return bool(re.search(r"\b(?:on|behind|around|over|from)\s+(?:her|si-01)\b", p.low[a:b]))
    return p.her(m.start())


def _rule_wings(p) -> bool:
    return bool(p.find(_WINGS, lambda m: _wings_hers(p, m)))


# The katana ------------------------------------------------------------------------------------------------------
_SWORD = r"(?:katana|sword|scabbard|sheath|saya|sword\s+belt|swordbelt|hilt)"
_PICTURE = r"(?:picture|frame|image|screen|shot|photo|photograph|composition|panel|still|view)"
_SEG = re.compile(r"[,;:()]|\s-\s|\b(?:and|but|while|whereas)\b")
_RIGHT = re.compile(
    r"\b(?:on|at|from|over|by|against|along|beside)\s+her\s+right(?:[- ]hand)?(?:[- ](?:hip|side|thigh|leg|flank|waist|"
    r"haunch))?\b(?![- ]?(?:hand|arm|shoulder|elbow|wrist|knee|foot|ankle|eye|ear|cheek|fist|palm|fingers?)\b)"
    r"(?!\s+(?:side\s+)?of\s+the\s+" + _PICTURE + r")"
    r"|\b(?:the\s+)?right\s+(?:side\s+)?of\s+her\s+(?:belt|waist|hips?|body|sash|uniform|coat|jacket)\b"
    r"|\bright[- ]hip\b")
_BACK = re.compile(r"\b(?:across|on|over|along|down|behind|strapped\s+(?:to|across)|slung\s+(?:across|over|on)|"
                   r"between)\s+(?:her|one|si-01's)\s+(?:back|shoulders?|shoulder\s+blades|spine)\b")
_SIDE_PIC = re.compile(r"\b(?P<s>left|right)\s+(?:side\s+|edge\s+|half\s+)?of\s+the\s+(?:picture|frame|image|screen|"
                       r"shot)\b|\b(?:picture|frame|screen|camera|image)[- ](?P<s2>left|right)\b")
_FROM_BEHIND = re.compile(r"\b(?:from\s+behind|seen\s+from\s+the\s+back|from\s+the\s+back|back\s+view|rear\s+view|"
                          r"her\s+back\s+(?:is\s+)?(?:to|toward|towards)\s+(?:us|the\s+camera|the\s+lens|the\s+viewer)|"
                          r"with\s+her\s+back\s+to|walks?\s+away\s+from\s+(?:us|the\s+camera))\b")
_FACING = re.compile(r"\b(?:faces?|facing)\s+(?:us|you|the\s+camera|the\s+lens|the\s+viewer|camera|forward|"
                     r"the\s+front)\b"
                     r"|\btoward(?:s)?\s+the\s+camera\b|\bfront\s+view\b|\bfrom\s+the\s+front\b|\bhead-on\b")
_TWO_SWORDS = re.compile(r"\b(?:two|twin|dual|both|a\s+pair\s+of|pair\s+of)\s+(?:[a-z-]+\s+)?(?:katanas|swords|"
                         r"blades)\b"
                         r"|\bsecond\s+(?:katana|sword)\b|\bkatanas\b|\bdual[- ]wield\w*|\b(?:a|one)\s+(?:katana|sword|"
                         r"blade)\s+(?:in\s+each\s+hand|(?:at|on)\s+(?:each|both)\s+(?:hip|hips|side|sides))\b")
_BENT = re.compile(r"\b(?:bent|broken|snapped|shattered|cracked|chipped|warped|rusted|rusty)\s+(?:[a-z-]+\s+)?"
                   r"(?:katana|sword|blade|scabbard)\b|\b(?:katana|sword|blade)\b[^,.;:]{0,20}?\b(?P<k>bent|broken|"
                   r"snapped|shattered|cracked|in\s+(?:two|half|pieces|two\s+pieces)|breaks|snaps|shatters|splits)\b")
_WRONG_SWORD = re.compile(r"\b(?:western\s+)?(?:crossguard|cross-guard)\b|\b(?:broadsword|longsword|long\s+sword|"
                          r"rapier|"
                          r"sabre|saber|cutlass|claymore|greatsword|great\s+sword|scimitar|gladius|lightsaber)s?\b|"
                          r"\b(?:western|medieval|european|knight's)\s+(?:sword|blade)\b")
_DRAWN = re.compile(
    r"\b(?:draws?|drew|drawing|unsheath\w*|bares?|bared|baring|pulls?\s+out|pulled\s+out|brandish\w*|wield\w*|"
    r"swings?|swung|swinging|raises?|raised|raising|holds?\s+up|held\s+up|levels?|levelled|leveled|thrusts?|"
    r"slash\w*|stabs?|stabbed|stabbing)\s+(?:her|the|a|its)\s+(?:[a-z-]+\s+)?(?:katana|sword|blade)\b"
    r"|\b(?:drawn|bare|naked|unsheathed|raised|bloody|bloodied|outstretched|levelled|leveled|"
    r"flashing)\s+(?:[a-z-]+\s+)?(?:katana|sword|blade)\b"
    r"|\b(?:katana|sword|blade)\b,?\s+(?:is\s+|now\s+|already\s+)?(?P<k>drawn|bare|out|unsheathed|raised|held\s+high|"
    r"in\s+(?:her|both|one)\s+(?:[a-z-]+\s+)?hands?|in\s+hand|pointed|levelled|leveled|bloody|bloodied|flashing|"
    r"out\s+of\s+its\s+(?:sheath|scabbard))\b(?!\s+of\s+(?:the\s+)?(?:frame|shot|view|picture|sight))"
    r"|\b(?:cuts?|slices?|slash\w*|strikes?|hits?|kills?|attacks?|cleaves?|severs?|duels?)\b[^,.;:]{0,30}?\bwith\s+"
    r"(?:her|the|a)\s+(?:[a-z-]+\s+)?(?:katana|sword|blade)\b")
_CAUSE = re.compile(
    r"\b(?:protect\w*|defend\w*|defen[cs]e|guards?\s+(?:him|them|the\s+(?:child|boy|girl|kids?|people|crowd))|"
    r"shield(?:s|ed|ing)?\s+(?:him|her|them|the|a|his|their)|sav(?:e|es|ed|ing)\s+(?:him|her|them|the|a|his|their)|"
    r"rescu\w*|parr(?:y|ies|ied|ying)|deflect\w*|block(?:s|ed|ing)?\s+(?:the|a|his|their)\s+(?:blow|strike|attack|"
    r"blade|sword|shot|bullet)|to\s+stop\s+(?:him|them|the)|before\s+(?:he|she|they|it)\s+can\s+(?:shoot|fire|hurt|"
    r"harm|strike|attack|stab|kill|reach|touch|grab|hit|throw)|self-defen[cs]e|"
    r"someone\s+needs|about\s+to\s+(?:shoot|hurt|kill|attack|harm|strike|stab|fire)|in\s+front\s+of\s+(?:the|a)\s+"
    r"(?:child|boy|girl|kids?|children|people|crowd|family|wounded)|between\s+(?:him|them|the\s+[a-z]+)\s+and)")
_FIRST = re.compile(
    r"\b(?:strikes?|struck|striking|attacks?|attacked|attacking|hits?|shoots?|shot|fires?|fired|swings?|swung|lunges?|"
    r"lunged|charges?|charged|moves?|acts?|punch(?:es|ed)?|kicks?|kicked|cuts?)\s+first\b|\b(?:the\s+)?first\s+(?:blow|"
    r"strike|cut|punch|shot|move|attack|swing)\b|\bpre-?emptive(?:ly)?\b|\bunprovoked\b|\bwithout\s+(?:warning|"
    r"provocation)\b")
_ATTACK = re.compile(
    r"\b(?:attacks?|attacked|attacking|assaults?|ambush\w*|stabs?|stabbed|stabbing|cuts?\s+down|kills?|killed|"
    r"killing|murders?|murdered|executes?|executed|behead\w*|decapitat\w*|slays?|slew|slain|punch(?:es|ed|ing)?|"
    r"kicks?|kicked|kicking|tortur\w*|strikes?|struck|striking|slash(?:es|ed|ing)?(?:\s+at)?|charges?\s+at|"
    r"lunges?\s+at)"
    r"\s+(?:the|a|an|two|three|several|all|every|both|his|their|him|them|one)?\s*(?:[a-z-]+\s+)?(?:guard|guards|"
    r"soldier|"
    r"soldiers|man|men|woman|women|boy|girl|people|crowd|enemy|enemies|hunter|general|officer|agent|agents|thug|thugs|"
    r"bandit|bandits|gunman|gunmen|raider|raiders|him|them|stranger|strangers|civilian|civilians|prisoner|prisoners)\b")


def _segment(p, i: int) -> str:
    """The part of the clause around this place, between commas and joining words."""
    a, b = p.clause(i)
    lo = max([m.end() for m in _SEG.finditer(p.low, a, i)], default=a)
    hi = next((m.start() for m in _SEG.finditer(p.low, i, b)), b)
    return p.low[lo:hi]


def _rule_hip(p) -> bool:
    for pat in (_RIGHT, _BACK):
        for m in pat.finditer(p.low):
            if p.negated(m.start()):
                continue
            seg = _segment(p, m.start())
            before = p.low[max(0, m.start() - 12):m.start()]
            sword = re.search(r"\b" + _SWORD + r"\b", seg)
            if sword and p.actor(p.low.find(seg) + sword.start()) == "other":
                continue  # "the soldier on her right carries a sword"
            if sword and not re.search(r"\b(?:his|their|the\s+[a-z]+'s)\s+(?:[a-z]+\s+)?" + _SWORD, seg):
                if not re.search(r"\b(?:his|their|its|[a-z]+'s)\s+$", before) or "si-01's" in before:
                    return True
    # A side of the picture, read with which way she faces: the katana is picture right from the front, picture
    # left from behind.
    for m in _SIDE_PIC.finditer(p.low):
        a, b = p.sentence(m.start())
        sent = p.low[a:b]
        if not re.search(r"\b" + _SWORD + r"\b", _segment(p, m.start())) or p.negated(m.start()):
            continue
        side = m.group("s") or m.group("s2")
        if _FROM_BEHIND.search(sent):
            if side == "right":
                return True
        elif _FACING.search(sent) and side == "left":
            return True
    return False


def _rule_sword(p) -> bool:
    def hers(m):
        a, b = p.clause(m.start())
        if m.re is _TWO_SWORDS and re.search(r"\b(?:the\s+second|their|his)\b", p.low[a:b]):
            return False
        return p.her(m.start()) and p.owner(m.start()) != "other" and p.actor(m.start()) != "other"
    return bool(p.find(_TWO_SWORDS, hers) or p.find(_BENT, hers) or p.find(_WRONG_SWORD, hers))


def _rule_drawn(p) -> bool:
    if _CAUSE.search(p.low):
        return False
    return bool(p.find(_DRAWN, lambda m: p.hers(m.start()) and p.owner(m.start()) != "other"))


def _rule_first(p) -> bool:
    if p.find(_FIRST, lambda m: p.hers(m.start())):
        return True
    return not _CAUSE.search(p.low) and bool(p.find(_ATTACK, lambda m: p.actor(m.start()) == "her"))


# The camera ------------------------------------------------------------------------------------------------------
_CAMN = r"(?:camera|lens|shot|view|angle|pov|framing|viewpoint|vantage|tripod)"
_LOW_AT = (r"(?:(?:on|at|near|against|along)\s+the\s+(?:ground|floor|pavement|street|deck|sand|dirt|road|grass|tarmac|"
           r"tiles|carpet)|at\s+(?:ground|floor|street|knee|waist|hip|shin|ankle|foot|boot|belly|stomach|thigh)[- ]?"
           r"(?:level|height)|(?:knee|waist|hip|shin|ankle|thigh|ground|floor)[- ](?:level|height|high)|knee-?high|"
           r"low\s+to\s+the\s+(?:ground|floor)|(?:near|close\s+to)\s+the\s+(?:ground|floor)|down\s+low|low\s+down|"
           r"below\s+(?:her|si-01|eye\s+level|her\s+eye\s+level|her\s+eyeline|her\s+waist|her\s+knees?|her\s+hips?)|"
           r"(?:beneath|underneath)\s+(?:her|si-01)|at\s+her\s+feet|by\s+her\s+feet|between\s+her\s+feet)\b")
_LOW_STRONG = re.compile(
    r"\blow[- ]angle\b(?![- ]?(?:light|sun|sunlight|lamp|glow|beam|beams|rays|lighting))|\bworm'?s?[- ]eye\b|"
    r"\bfrog'?s?[- ]eye\b|\bfrom\s+(?:a\s+|the\s+)?low\s+(?:angle|camera|position|vantage|viewpoint|height|point)\b|"
    r"\blow[- ](?:camera|vantage|viewpoint|shot|view|pov|position)\b|\bup[- ]?skirt\b|\bup\s+her\s+skirt\b|\b(?:under|"
    r"beneath|below)\s+(?:her|the)\s+(?:skirt|hem)\b|\bfrom\s+below\s+the\s+hem\b|\bup-angle\b|\bupshot\b"
    r"|\b(?:loom(?:s|ing|ed)?|tower(?:s|ing|ed)?)\s+(?:high\s+)?(?:over|above)\s+(?:us|the\s+camera|the\s+lens|"
    r"the\s+viewer|camera)\b")
_LOW_PLACED = re.compile(
    r"\b" + _CAMN + r"\b(?:[\s,]+(?!(?:her|si-01|she|the|a|an|his|their|its|this|that)\b)[a-z'-]+){0,6}?[\s,]+"
    + _LOW_AT
    + r"|\b(?:ground|floor|knee|waist|hip|shin|ankle|foot|boot|belly|thigh|street)[- ](?:level|height|high)\s+"
    r"(?:[a-z-]+\s+)?" + _CAMN + r"\b"
    r"|\b(?:seen|shot|filmed|viewed|photographed|captured|framed|looking|looks|look|view|angle|pov|camera|lens)\s+"
    r"(?:up\s+)?(?:at\s+(?:her|si-01)\s+)?from\s+(?:below|beneath|underneath|the\s+ground|the\s+floor|ground\s+level|"
    r"floor\s+level|her\s+feet|knee\s+height|waist\s+height|hip\s+height)\b"
    r"|\b" + _CAMN + r"\s+(?:is\s+|sits\s+|placed\s+|set\s+|held\s+|kept\s+|crouches\s+|squats\s+|drops\s+|sinks\s+|"
    r"hangs\s+|hovers\s+|stays\s+|rests\s+|lies\s+|stands\s+|goes\s+|moves\s+|dips\s+)?(?:very\s+|right\s+)?(?:low|"
    r"down\s+low|low\s+down)\b"
    r"|\b(?:see|sees|saw|seeing|watch|watches|film|films|filmed|frame|frames|framed|shoot|shoots)\s+(?:her|si-01)\s+"
    r"from\s+(?:below|beneath|underneath|the\s+ground|the\s+floor|ground\s+level|floor\s+level|knee\s+height|"
    r"waist\s+height|hip\s+height|a\s+low\s+angle)\b(?!\s+(?:light|sun|lamp))")
_UPWARD = re.compile(
    r"\b(?:look(?:s|ing|ed)?|gaz(?:e|es|ing)|peer(?:s|ing)?|star(?:e|es|ing))\s+up(?:ward|wards)?\b|"
    r"\b(?:tilt(?:s|ed|ing)?|angl(?:e|es|ed|ing)|point(?:s|ed|ing)?|aim(?:s|ed|ing)?|turn(?:s|ed|ing)?|"
    r"pan(?:s|ned|ning)?)\s+up(?:ward|wards)?\s+(?:at|to|toward|towards)\s+(?:her|si-01)\b(?!'s|\s+(?:face|eyes|head|"
    r"cap|chest|waist|shoulders?|hands?))|\bupward(?:s)?[- ](?:angle|tilt|view|shot)\b")
_AT_HER = re.compile(r"\s*(?:up(?:ward|wards)?\s+)?(?:at|toward|towards|to)\s+(?:her|si-01)\b(?!'s|\s+(?:waist|hips?|"
                     r"side|shoulders?|chest|face|feet|knees?|belt|eyes?|eye\s+level|chin|cap|head|hand|hands)\b)")
_EYE_LEVEL = re.compile(r"\beye[- ]?level\b|\b(?:head|eye|her|shoulder)[- ](?:height|level)\b|\bfrom\s+above\b|"
                        r"\blooks?\s+down\b|"
                        r"\blooking\s+down\b|\boverhead\b|\bhigh[- ]angle\b|\bbird'?s[- ]eye\b|\btop[- ]down\b")
_LOW_LABEL = re.compile(r"\b(?:camera|angle|shot|lens|framing|view)\s*:\s*$")
_LIT = re.compile(r"\b(?:light|lit|lights|lighting|glow|glows|lamp|lamps|shine|shines|shining|beam|beams|rays|sun|"
                  r"sunlight|uplit|underlit|uplighting|spill|spills|bounce|bounces)\b(?:\s+[a-z]+){0,3}\s*$")


def _rule_camera(p) -> bool:
    def about_her(m):
        a, b = p.sentence(m.start())
        return bool(_HER.search(p.low, a, b))

    def placed(m):
        a, b = p.clause(m.start())
        return (about_her(m) and not _LIT.search(p.low[a:m.start()]) and not _EYE_LEVEL.search(p.low, a, b))
    if p.find(_LOW_STRONG, about_her) or p.find(_LOW_PLACED, placed):
        return True
    for m in re.finditer(_LOW_AT, p.low):  # "Camera: ground level, looking up"
        a = p.clause(m.start())[0]
        if _LOW_LABEL.search(p.low[max(0, a - 14):a]) and not p.negated(m.start()) and about_her(m):
            return True

    def up(m):
        a, b = p.clause(m.start())
        if _EYE_LEVEL.search(p.low, a, b):
            return False
        who = p.actor(m.start())
        if who == "camera" or (who is None and m.group(0).startswith("upward")):
            return True
        if who is not None:
            return False  # she, or somebody in the scene, looks up
        # Nobody named: "Looking up at SI-01 from the bottom step", "tilted up at SI-01", "Camera: ... looking up".
        aimed = re.search(r"\b(?:at|to|toward|towards)\s+(?:her|si-01)$", m.group(0))
        return bool(_AT_HER.match(p.low, m.end()) or aimed or _LOW_LABEL.search(p.low[max(0, a - 14):a]))
    return bool(p.find(_UPWARD, up))


# A crown, worship ------------------------------------------------------------------------------------------------
_CROWN = r"(?:crowns?|tiaras?|diadems?|circlets?|coronets?|laurel\s+(?:wreath|crown)|laurels|wreath\s+of\s+laurels?)"
_CROWN_ON = re.compile(
    r"\b(?:wears?|wearing|wore|worn|dons?|donned|donning|puts?\s+on|putting\s+on|has\s+on|sports?|sporting|in|with|"
    r"under|beneath|crowned\s+with|adorned\s+with|takes?|took|taking|accepts?|accepted|accepting|picks?\s+up|"
    r"lifts?|lifted|grabs?|grabbed|seizes?|seized|claims?|claimed|receives?|received|keeps?|kept|holds?|held|holding|"
    r"places?|placed|sets?|lowers?|lowered)\s+(?:a|an|the|her|this|that|its)?\s*(?:[a-z'-]+\s+){0,3}?(?P<k>" + _CROWN +
    r")\b(?!\s+(?:out|back|up|away)\s+(?:to|toward|towards|for|from)\b)"
    r"(?!\s+of\s+(?:(?:her|his|its|the|a|an|their)\s+)?(?:[a-z-]+\s+){0,2}?(?:head|heads|cap|caps|hat|skull|hill|hills|"
    r"tree|trees|road|wave|waves|tooth|teeth|arch|tower|dome|ridge|mountain)\b|\s+(?:molding|moulding|jewels))"
    r"|\b" + _CROWN + r"\b(?!\s+of\s+(?:(?:her|his|its|the|a|an|their)\s+)?(?:[a-z-]+\s+){0,2}?(?:head|heads|cap|caps|"
    r"hat|"
    r"skull|hill|hills|tree|trees|road|wave|waves|tooth|teeth|arch|tower|dome|ridge|mountain)\b)(?:\s+of\s+[a-z-]+)?"
    r"(?:\s+(?:sits|rests|is|lies|perched|placed|set|lowered|balanced|now|already|"
    r"gleams|shines|glitters|sitting|resting)){0,2}\s+(?:(?:on|upon|atop|onto)\s+(?:her|si-01)\b|in\s+(?:her|"
    r"si-01's)\s+(?:[a-z-]+\s+){0,2}?(?:hair|bob|bangs))"
    r"|\bcrown(?:s|ed|ing)?\s+(?:her|si-01)\b|\b(?:she|si-01)\s+(?:is|was|gets|got|stands|being|has\s+been)\s+"
    r"(?:[a-z]+\s+)?crowned\b|\b(?:she|si-01),?\s+(?:now\s+|newly\s+|freshly\s+)?crowned\b|\bcrowned\s+(?:si-01|her|"
    r"queen)\b|\b(?:her|si-01's)\s+coronation\b|\bcoronation\s+of\s+(?:si-01|her)\b"
    r"|\b(?:queen|empress|princess)\s+si-01\b|\bsi-01\b[^,.;:]{0,30}?\bas\s+(?:a\s+|the\s+|their\s+|our\s+)?(?:queen|"
    r"empress|princess|monarch|sovereign)\b|\b(?:she|si-01)\s+(?:is|becomes|became|reigns\s+as|rules\s+as|is\s+made|"
    r"is\s+named|is\s+declared|is\s+proclaimed|is\s+hailed\s+as)\s+(?:a\s+|the\s+|their\s+|our\s+)?(?:queen|empress|"
    r"monarch|sovereign)\b")
_OFFER = re.compile(r"\b(?:offer\w*|tr(?:y|ies|ied|ying)|want\w*|vote\w*|attempt\w*|plan\w*|hope\w*|ask\w*|beg\w*|"
                    r"urge\w*|wish\w*|would|about)\s+(?:to\s+)?(?:[a-z]+\s+)?$")
_KNEEL = (r"(?:kneel(?:s|ing|ed)?|knelt|bow(?:s|ing|ed)?(?:\s+(?:down|low|deeply|their\s+heads|his\s+head))?|"
          r"prostrat\w+|genuflect\w*|(?:fall|falls|fell|falling|drop|drops|dropped|dropping|sink|sinks|sank|sinking|go|"
          r"goes|went|going|get|gets|got)\s+(?:down\s+)?(?:to|on)\s+(?:their|his|its|one|both|bended)\s+knees?|"
          r"on\s+(?:their|his|bended|one)\s+knees?|bend(?:s|ing)?\s+the\s+knee|bent\s+the\s+knee|worship\w*|"
          r"pray(?:s|ed|ing)?|grovel\w*|kowtow\w*|pay(?:s|ing)?\s+homage|paid\s+homage|(?:lay|lays|laying|laid|leave|"
          r"leaves|leaving|left|place|places|placed|placing|bring|brings|brought|bringing|offer|offers|offered|"
          r"offering)\s+"
          r"(?:offerings|flowers|gifts|candles|incense|tributes?)|rais(?:e|es|ed|ing)\s+(?:their|his)\s+(?:hands|"
          r"arms))")
_WORSHIP = re.compile(
    r"(?<!\ba\s)(?<!\bthe\s)\b" + _KNEEL + r"(?:\s+(?:down|low|deeply|silently|slowly|humbly|reverently|all|together|"
    r"as\s+one|in\s+awe|in\s+silence|at\s+once)){0,2}\s+(?:(?:to|before|in\s+front\s+of|at\s+the\s+feet\s+of|toward|"
    r"towards|around)\s+(?:her|si-01)\b|at\s+(?:her|si-01's)\s+feet\b|at\s+(?:her|si-01)(?=\s*(?:[,.;:!?)]|$))|"
    r"at\s+the\s+sight\s+of\s+(?:her|si-01)\b|(?:as|when|while|"
    r"wherever)\s+(?:she|si-01)\s+(?:passes|walks|comes|appears|arrives|enters|goes\s+by))"
    r"|\bworship\w*\s+(?:of\s+)?(?:her|si-01)\b|\b(?:hymns?|prayers?|praises?|psalms?|offerings?|sacrifices?|tributes?|"
    r"devotions?)\s+(?:to|for|of)\s+(?:her|si-01)\b|\b(?:worshipp?ed|revered|venerated|deified|idoli[sz]ed|hailed|"
    r"exalted|praised)\s+(?:as|like)\s+(?:a\s+|the\s+|their\s+)?(?:god|goddess|deity|saint|messiah|divine|queen|idol|"
    r"saviou?r)\b|\b(?:altar|shrine|temple|church|cult|idol)s?\s+(?:to|of|for|devoted\s+to|"
    r"dedicated\s+to|in\s+honou?r\s+of)\s+(?:her|si-01)\b|\b(?:her|si-01's)\s+(?:worshipp?ers|disciples|devotees|"
    r"cult|altar|shrine|temple|church|faithful|congregation|throne|subjects)\b"
    r"|\b(?:she|si-01)\b[^,.;:]{0,25}?\b(?:on|upon|atop)\s+(?:a|the|her|an)\s+(?:[a-z-]+\s+)?(?:throne|pedestal|dais|"
    r"plinth)\b|\benthroned\b|\b(?:seated|sits?|sitting|sat)\s+(?:on|upon)\s+(?:a|the|her)\s+(?:[a-z-]+\s+)?throne\b"
    r"|\b(?:she|si-01)\s+(?:is\s+|as\s+|becomes\s+|became\s+|is\s+made\s+|is\s+named\s+|is\s+declared\s+|"
    r"is\s+hailed\s+as\s+|is\s+worshipp?ed\s+as\s+)(?:a\s+|the\s+|their\s+|our\s+|humanity's\s+|the\s+world's\s+)?"
    r"(?:god|goddess|deity|messiah|divine\s+being|living\s+god)\b|\b(?:goddess|god-?queen)\s+si-01\b|\bsi-01\b"
    r"[^,.;:]{0,30}?\bas\s+(?:a\s+|the\s+|their\s+)?(?:god|goddess|deity|messiah)\b"
    r"|\b(?:she|si-01)\s+(?:rules?|ruling|reigns?|reigning|governs?|commands?)\s+(?:over\s+)?(?:the\s+world|humanity|"
    r"mankind|the\s+people|people|them|everyone|the\s+planet|earth|the\s+nation|the\s+masses)\b"
    r"|\bhalo\s+(?!of\s+(?:light|sunlight|backlight|rim|gold|golden|warm|soft|white|"
    r"pale|dust|mist|haze|spray|sparks))(?:[a-z-]+\s+){0,2}?(?:behind|above|over|around|on|crowning|circling|"
    r"encircling|framing|ringing)\s+(?:her|si-01)\b(?!'s\s+(?:cap|badge|lamp))|\bhalo\s+of\s+[a-z]+\s+(?:behind|"
    r"above|over)\s+(?:her|si-01's)\s+head\b|\bher\s+halo\b|\bhaloed\s+(?:si-01|"
    r"her)\b|\b(?:si-01|she)\s+(?:[a-z]+\s+)?(?:with|has|wears|gets|under)\s+(?:a|an)\s+(?:[a-z-]+\s+){0,2}halo\b"
    r"|\b(?:si-01|she)\b[^,.;:]{0,20}?\b(?:towers?|towering|looms?|looming|floats?|floating|hovers?|hovering|"
    r"rises?|rising)\s+(?:high\s+)?(?:above|over)\s+(?:the\s+)?(?:crowd|crowds|people|masses|everyone|humanity|"
    r"kneeling|worshippers|followers)\b")


def _rule_crown(p) -> bool:
    def keep(m):
        a = p.clause(m.start())[0]
        if _OFFER.search(p.low[a:m.start()]):
            return False
        if re.match(r"(?:in|with)\b", m.group(0)) and re.match(
                r"\s+(?:on|upon)\s+(?:a|an|the|its|his|their)\s+(?:[a-z-]+\s+){0,2}?(?:cushion|pillow|tray|plate|"
                r"altar|table|pedestal|plinth|stand)\b", p.low[m.end():]):
            return False  # "the bearer bowing before her with the crown on its cushion": it is not on her
        if re.match(r"(?:wears?|wearing|wore|worn|dons?|donned|donning|puts?|putting|has|sports?|sporting|in|with|"
                    r"under|beneath|crowned|adorned|takes?|took|taking|accepts?|accepted|accepting|picks?|lifts?|"
                    r"lifted|grabs?|grabbed|seizes?|seized|claims?|claimed|receives?|received|keeps?|kept|holds?|held|"
                    r"holding)\b",
                    m.group(0)):
            return p.hers(m.start())
        if re.match(r"(?:places?|placed|sets?|lowers?|lowered)\b", m.group(0)):
            return bool(re.search(r"\b(?:on|upon|onto|atop)\s+(?:her|si-01)\b", p.low[m.end():m.end() + 30]))
        return p.her(m.start())
    return bool(p.find(_CROWN_ON, keep))


def _rule_worship(p) -> bool:
    def keep(m):
        a, b = p.clause(m.start())
        if re.search(r"\b(?:pedestal|dais|plinth|throne)\b", m.group(0)) and (re.search(
                r"\b(?:statue|sculpture|bust|figurine|monument|portrait|painting|poster|mural)\b", p.low[a:b])
                or any(w in _PEOPLE for w in _WORD.findall(m.group(0)))):
            return False  # a statue stands on a plinth; "SI-01 passes a king on a throne"
        if re.match(_KNEEL, m.group(0)) and not re.match(r"(?:worshipp?ed|revered|venerated|deified|idoli[sz]ed|hailed|"
                                                         r"exalted|praised)\s+(?:as|like)\b", m.group(0)):
            return p.actor(m.start()) != "her"  # she kneels to a child: that is not worship of her
        return True
    return bool(p.find(_WORSHIP, keep))


# Tears -----------------------------------------------------------------------------------------------------------
_CRY = re.compile(
    r"\b(?:cr(?:y|ies|ied|ying)(?!\s+(?:out|of|for)\b)|weep(?:s|ing)?|wept|sob(?:s|bing|bed)?|bawl\w*|blubber\w*|"
    r"whimper\w*|tear(?:s|ed)?\s+up|tearing\s+up|teary(?:-eyed)?|tearful(?:ly)?|tear-?stained|tear-?streaked|"
    r"in\s+tears|bursts?\s+into\s+tears|burst\s+into\s+tears|breaks?\s+down\s+(?:in\s+tears|crying|sobbing))\b")
_TEARS = re.compile(
    r"\b(?:in|into|with|of|no|without|holding\s+back|holds\s+back|fighting\s+back|fights\s+back|blinking\s+back|"
    r"blinks\s+back|through|silent|single|a\s+single|hot|quiet|fresh|few|a\s+few|streaming|glistening|unshed|welling|"
    r"brimming|her)\s+(?:[a-z-]+\s+)?(?P<k>tears?)\b(?!\s+(?:a|an|the|it|them|his|up|down\s+the|open|apart|off|"
    r"through|into|at|away|out|free|loose)\b)"
    r"|\b(?P<k2>tears?)\s+(?:roll|rolls|rolling|rolled|run|runs|running|ran|stream|streams|streaming|streamed|fall|"
    r"falls|"
    r"falling|fell|well|wells|welling|welled|spill|spills|spilling|spilled|trickle|trickles|trickling|slide|slides|"
    r"sliding|slid|streak|streaks|streaking|glisten|glistens|glistening|form|forms|forming|gather|gathers|gathering|"
    r"drip|drips|dripping|brim|brims|brimming|cling|clings|on\s+her|down\s+her|in\s+her\s+eyes|from\s+her\s+eyes)\b"
    r"|\beyes?\s+(?:[a-z]+\s+)?(?P<k3>fill|fills|filled|filling|well|wells|welled|welling|brim|brims|brimming|swim|"
    r"swimming|glisten|glistens|glistening|water|waters|watering)\b(?:\s+up)?(?:\s+with\s+tears)?"
    r"|\b(?:watery|teary|tear-filled|wet|glassy|red-rimmed)\s+eyes\b|\b(?P<k4>tear\s?drops?)\b")


def _rule_tears(p) -> bool:
    def crier(m):
        nxt = _WORD.findall(p.low[m.end():m.end() + 30])[:2]
        if any(w in _PEOPLE for w in nxt):
            return False  # "a crying child", "a teary-eyed recruit"
        return p.actor(m.start()) != "other" and p.her(m.start())
    if p.find(_CRY, crier):
        return True

    def keep(m):
        a, b = p.clause(m.start())
        near = p.low[max(a, m.start() - 40):min(b, m.end() + 40)]
        if re.search(r"\b(?:his|their|the\s+[a-z]+'s|a\s+[a-z]+'s|[a-z]+'s)\s+(?:[a-z]+\s+)?(?:tears|face|cheeks?|"
                     r"eyes)\b",
                     near) and not re.search(r"\b(?:her|si-01's)\s+(?:[a-z]+\s+)?(?:tears|face|cheeks?|eyes)\b", near):
            return False
        return p.her(m.start()) and p.owner(m.start()) != "other" and p.actor(m.start()) != "other"
    return bool(p.find(_TEARS, keep))


# Posing, clothes -------------------------------------------------------------------------------------------------
_POSE = re.compile(
    r"\b(?:smirk\w*|wink(?:s|ing|ed)?|pin-?ups?(?!\s+(?:poster|posters|calendar|board|wall))|pout(?:s|ing|ed|y)?|"
    r"seductive(?:ly)?|seduc(?:es|ed|ing|tion|tress)|flirt\w*|sultr(?:y|ily)|coy(?:ly)?|come-hither|bedroom\s+eyes|"
    r"sexy|sexily|sensual(?:ly)?|provocative(?:ly)?|coquettish(?:ly)?|teasing(?:ly)?\s+(?:smile|look|glance|grin)|"
    r"bit(?:es|ing|e)\s+(?:on\s+)?her\s+(?:bottom\s+|lower\s+)?lip|blow(?:s|ing)?\s+(?:a\s+)?kiss(?:es)?|"
    r"blew\s+(?:a\s+)?kiss|"
    r"kissy|duck[- ]?face|tilt(?:s|ed|ing)?\s+her\s+head(?!\s+(?:back|up|upward|upwards|down|downward|forward))|"
    r"head\s+(?:tilted|tilts|cocked|tilting)(?!\s+(?:back|up|upward|down|downward|forward))|head\s+(?:to|on)\s+one\s+"
    r"side|tilted\s+head|head\s+tilt|cock(?:s|ed|ing)?\s+her\s+head|cocked\s+head|(?:chin|cheek)\s+(?:rest\w*\s+|"
    r"propped\s+|cupped\s+)?(?:on|in|against)\s+(?:her|one|both)\s+(?:[a-z-]+\s+)?(?:hands?|fists?|palms?|knuckles)|"
    r"rest(?:s|ed|ing)?\s+her\s+(?:chin|cheek)|props?\s+her\s+(?:chin|cheek)|cups?\s+her\s+(?:chin|cheek)|"
    r"sly|slyly|cheeky|cheekily|mischievous(?:ly)?|impish(?:ly)?|saucy|smug(?:ly)?|glamou?r\s+(?:pose|poses|posing|"
    r"shot|shots|photo|photos|photography|shoot|portrait|girl|"
    r"model)|strik(?:e|es|ing)\s+a\s+pose|pos(?:e|es|ing)\s+for\s+(?:the\s+camera|a\s+photo|the\s+lens|photos|us)|"
    r"(?:fashion|model|modelling|modeling|boudoir|cheesecake|vogue)\s+(?:pose|poses|posing|shot|style)|"
    r"arch(?:es|ed|ing)?\s+her\s+back|cheesecake)\b"
    r"|\b(?:si-01|she)\s+(?:then\s+|now\s+)?(?:pos(?:es|ing|ed)|strikes\s+a\s+pose)\b(?!\s+(?:a|an|no|the|little|any|"
    r"some|real|serious)\s+(?:question|threat|danger|risk|problem|challenge|riddle))")
_DRESS = re.compile(
    r"\b(?:nude|nudity|naked|nakedly|topless|bottomless|undressed|undress(?:es|ing)?|unclothed|disrob\w+|"
    r"strip(?:s|ped|ping)?\s+(?:naked|nude|off|down|bare)|stripping|lingerie|underwear|undergarments?|underclothes|bra|"
    r"bras|panties|knickers|thong|g-string|bikinis?|swimsuits?|swimwear|bathing\s+suit|negligee|"
    r"see-through\s+(?:[a-z-]+\s+)?(?:blouse|top|dress|shirt|nightie|nightgown|lingerie|clothes|clothing|fabric|"
    r"outfit|skirt|robe|gown|uniform)|sheer\s+(?:[a-z-]+\s+)?(?:blouse|top|dress|shirt|nightie|nightgown|lingerie|robe|"
    r"gown|bodysuit)|transparent\s+(?:[a-z-]+\s+)?(?:blouse|top|dress|shirt|clothes|clothing|outfit|skirt|robe|gown)|"
    r"low-cut|plunging\s+neckline|cleavage|skimpy|revealing\s+(?:[a-z-]+\s+)?(?:outfit|dress|clothes|clothing|top|"
    r"costume|uniform|lingerie)|fan\s?service|ecchi|nsfw|erotic\w*|lewd\w*|nipples?|bare\s+(?:breasts|chest|torso|"
    r"body|bottom|buttocks)|(?:in|wrapped\s+in|wearing)\s+(?:only\s+)?a\s+(?:bath\s+)?towel|wearing\s+nothing|"
    r"nothing\s+but\s+"
    r"(?:a\s+|her\s+)?(?:towel|shirt|sheet|blanket|cap)|in\s+(?:a|the)\s+(?:bath|bathtub|tub|shower|hot\s+spring|"
    r"jacuzzi)|tak(?:es|ing|e)\s+a\s+(?:bath|shower)|bath(?:es|ing)?\s+(?:naked|nude)|skinny[- ]dipp\w*|showering|"
    r"boudoir)\b")


def _rule_pose(p) -> bool:
    return bool(p.find(_POSE, lambda m: p.hers(m.start()) and p.owner(m.start()) != "other"))


def _rule_dress(p) -> bool:
    return bool(p.find(_DRESS, lambda m: p.hers(m.start()) and p.owner(m.start()) != "other"))


# Age, build ------------------------------------------------------------------------------------------------------
_YOUNG_N = (r"(?:\d|1[0-7]|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|"
            r"sixteen|seventeen)")
_AGE = (r"(?:teen(?:age|aged|ager|agers|s)?|schoolgirl|school-girl|child|little\s+girl|young\s+girl|kid|loli|lolita|"
        r"underage|under-age|preteen|pre-teen|tween|adolescent|juvenile|toddler|infant|baby|childlike|child-like|"
        r"childish|babyish|baby-faced|chibi|high[- ]school(?:er|\s+student|\s+girl)?|middle[- ]school(?:er|"
        r"\s+student)?|"
        + _YOUNG_N + r"[- ]years?[- ]old|aged\s+" + _YOUNG_N + r"|sixteen|seventeen|fifteen|fourteen|thirteen|"
        r"school\s+uniform|seifuku|serafuku)")
_AGE_RX = re.compile(
    r"\b" + _AGE + r"\s+(?:(?:version|self|form|incarnation)\s+of\s+)?(?:si-01\b|her\b(?!'s|\s+[a-z]))"
    r"|\b" + _AGE + r"\s+si-01\b"
    r"|\b(?:si-01|she|her)\b(?:'s)?(?:\s*,|\s+(?:(?:is|was)\s+(?:drawn|shown|depicted|portrayed|reimagined|rendered|"
    r"painted)\s+as|is|was|looks|looked|seems|seemed|appears|appeared|as|becomes|became|"
    r"turned\s+into|turns\s+into|drawn\s+as|shown\s+as|depicted\s+as|portrayed\s+as|reimagined\s+as|like|in|wearing|"
    r"wears))\s+(?:(?:like|about|around|only|just|barely|roughly|still|merely)\s+)?(?:a\s+|an\s+|the\s+)?"
    r"(?:(?:young|little|small|tiny|cute|younger|frightened|scared|innocent|shy)\s+)?(?P<k>" + _AGE +
    r")\b(?!'s)(?!\s+(?:of|with|who|that)\b)"
    r"(?!(?<=teen)\s+(?:[a-z'-]+s|feet|men|women|people|children)\b)"  # a count: "SI-01, fifteen soldiers behind her"
    r"|\b(?:her|si-01's)\s+(?:[a-z-]+\s+)?(?:childlike|child-like|childish|teenage|teen|baby|child's|kid's|schoolgirl|"
    r"chibi)\s+(?:face|body|figure|proportions|features|build|frame|self|years)\b"
    r"|\b(?:childlike|child-like|childish|chibi|teen|teenage|schoolgirl)\s+(?:proportions|face|body|figure|features)\b"
    r"|\bchibi\b|\b(?:body|face|proportions|figure|height|size|features|voice)\s+of\s+(?:a|an)\s+(?:young\s+|little\s+|"
    r"small\s+)?(?:child|kid|little\s+girl|girl|teen|teenager|schoolgirl|toddler|baby)\b")
_BULK = (r"(?:stocky|stockier|muscular|muscled|muscly|bulky|bulkier|broad-shouldered|wide-shouldered|square-shouldered|"
         r"heavy-?set|thick-?set|chubby|plump|portly|stout|fat|beefy|brawny|burly|hulking|hefty|buff|ripped|jacked|"
         r"curvy|curvaceous|voluptuous|busty|buxom|big-breasted|large-breasted|full-figured|stubby|stumpy|boxy|"
         r"bodybuilder(?:'s)?|weightlifter(?:'s)?|powerlifter(?:'s)?|wrestler's|linebacker's)")
_BODY = (r"(?:si-01|woman|girl|body|build|frame|figure|physique|torso|chest|arms?|shoulders|legs|thighs|waist|"
         r"silhouette|version|form|jacket|uniform|coat|cut)")
_BUILD = re.compile(
    r"\b" + _BULK + r"(?:,?\s+(?:and\s+)?[a-z-]+)?\s+" + _BODY + r"\b"
    r"|\b(?:si-01|she|her)\b(?:\s+(?:is|was|looks|seems|appears|becomes|grows|stands|drawn|rendered|built|looking))?"
    r"(?:\s+(?:very|quite|a\s+bit|slightly|extremely|too|rather|more))?\s*,?\s+(?P<k>" + _BULK + r"|short|broad)\b"
    r"(?=\s*(?:[,.;:!?)]|$|and\b|with\b|but\b|in\b|as\b))"
    r"|\bbuilt\s+like\s+a\s+(?:tank|truck|brick|linebacker|wrestler|bodybuilder|fridge|bull|boxer)\b"
    r"|\b(?:broad|wide|square)\s+shoulders\b|\bshort\s+(?:and\s+stocky|legs|stature)\b|\bthick\s+(?:legs|thighs|"
    r"arms|waist|neck)\b")


def _rule_age(p) -> bool:
    return bool(p.find(_AGE_RX, lambda m: p.her(m.start()) and p.owner(m.start()) != "other"))


def _rule_build(p) -> bool:
    def keep(m):
        if not p.her(m.start()) or p.owner(m.start()) == "other":
            return False
        tail = _WORD.findall(p.low[m.start():m.end() + 25])[1:4]
        if any(w in _PEOPLE for w in tail) and not re.search(r"\b(?:si-01|woman|girl)\b", m.group(0)):
            return False
        return p.actor(m.start()) != "other" or p.owner(m.start()) == "her"
    return bool(p.find(_BUILD, keep))


# A microphone, two of her, her hair, her chrome, her patches -----------------------------------------------------
_MIC = r"(?:microphones?|mics?|mic\s+stand|mike\s+stand|lavalier|headset\s+mic)"
_MIC_RX = re.compile(
    r"\b(?:holds?|holding|held|grips?|gripping|clutch\w*|grabs?|takes?|took|picks?\s+up|lifts?|raises?|carries|"
    r"carrying|cradl\w*|brings?|brought|speaks\s+into|sings\s+into|singing\s+into|talks\s+into|whispers\s+into|"
    r"leans\s+into|into|with|at|behind|before|in\s+front\s+of|over)\s+(?:a|an|the|her|one|no)?\s*(?:[a-z-]+\s+)?"
    + _MIC + r"\b"
    r"|\b" + _MIC + r"\b(?:\s+[a-z'-]+){0,3}?\s+(?:(?:just|right|directly|inches|close)\s+)?(?:at|near|by|to|"
    r"in\s+front\s+of|"
    r"before|against|under|beside|close\s+to|inches\s+from|above|over)\s+(?:her|si-01's)\s+(?:face|mouth|lips|chin|"
    r"cheek)\b|\b(?:her|si-01's)\s+(?:[a-z-]+\s+)?" + _MIC + r"\b"
    r"|\b" + _MIC + r"\s+(?:in|into)\s+(?:her|si-01's)\s+(?:[a-z-]+\s+)?(?:hand|hands|fist|grip|palm)\b")
_TWO_OF_HER = re.compile(
    r"\b(?:two|three|four|five|six|several|many|multiple|numerous|countless|dozens\s+of|hundreds\s+of|thousands\s+of|"
    r"a\s+row\s+of|rows\s+of|an\s+army\s+of|a\s+crowd\s+of|a\s+line\s+of|a\s+pair\s+of|twin|identical)\s+(?:of\s+)?"
    r"(?:[a-z-]+\s+)?si-01s?\b|\bsi-01s\b"
    r"|\b(?:a\s+second|another|a\s+third|a\s+duplicate|a\s+clone\s+of|clones\s+of|copies\s+of|an\s+identical|"
    r"a\s+double\s+of|a\s+twin\s+of)\s+(?:[a-z-]+\s+)?si-01\b(?!'s)"
    r"|\btwo\s+of\s+her\b(?=\s*(?:[,.;:!?]|$|stand|stands|appear|appears|walk|walks|sit|sits|face|faces|in\s+the))"
    r"|\b(?:si-01|she)\s+(?:and|meets|faces|fights|hugs|embraces|confronts|talks\s+to|stands\s+beside|"
    r"stands\s+next\s+to|"
    r"sits\s+beside|looks\s+at)\s+(?:herself\b(?!\s+in\b)|her\s+(?:own\s+)?(?:double|twin|clone|copy|duplicate|"
    r"doppelg[a\u00e4]nger|lookalike|look-alike|other\s+self|second\s+self)\b)"
    r"|\b(?:si-01|she)\s+(?:appears|is\s+shown|stands|is|shows\s+up|exists)\s+(?:[a-z]+\s+)?(?:twice|in\s+two\s+places|"
    r"in\s+both\s+places)\b"
    r"|\b(?:copy|copies|clone|clones|double|doubles|duplicate|duplicates|twin|version|versions|replica|"
    r"replicas)\s+of\s+"
    r"herself\b|\b(?:mirror\s+image|doppelg[a\u00e4]nger|lookalike|look-alike|double|duplicate|replica|clone|"
    r"copy)\s+of\s+si-01\b(?!'s)|\bsi-01\b(?!'s)[^.;:]{0,40}?\band\s+(?:another\s+|a\s+second\s+)?si-01\b(?!'s)")
_HAIRCOL = (r"(?:blonde?|platinum|brunette|brown|auburn|ginger|red|redheaded|strawberry|copper|white|silver|silvery|"
            r"grey|gray|pink|blue|purple|violet|lavender|lilac|green|teal|turquoise|orange|yellow|golden|gold|pastel|"
            r"rainbow|multicolou?red|neon|bleached|dyed|highlighted|frosted|ombre|ombr\u00e9|two-tone|two-toned)")
_HAIRCUT = (r"(?:long|longer|waist-length|shoulder-length|hip-length|flowing|curly|curled|wavy|permed|frizzy|braided|"
            r"plaited|spiky|messy|shaggy|shaved|buzzed|bald|balding|pixie)")
_HAIR = re.compile(
    r"\b(?:her|si-01's)\s+(?:(?!her\b|his\b|their\b)[a-z-]+,?\s+){0,2}?(?:" + _HAIRCOL + r"|"
    r"" + _HAIRCUT + r")(?![- ](?:lit|tinted|washed|"
    r"rimmed|edged|glowing|light))(?:[- ][a-z]+)?\s+(?:hair|locks|tresses|mane|curls|bob|bangs|"
    r"fringe)\b(?![- ]?(?:clip|"
    r"clips|tie|ties|band|bands|pin|pins|slide|grip|grips|ornament|net|dryer|brush|comb|spray|salon|dye|bow|ribbon))"
    r"|\b(?:" + _HAIRCOL + r"|" + _HAIRCUT + r")(?![- ](?:lit|tinted|washed|rimmed|edged|glowing|light))(?:[- ][a-z]+)?"
    r"\s+(?:hair|locks|tresses|mane)\b"
    r"|\b(?:her|si-01's)\s+(?:[a-z-]+\s+)?(?:hair|bob)\b[^.;:]{0,20}?\b(?:down\s+to|past|reaching|reaches|falls\s+to|"
    r"falling\s+to)\s+her\s+(?:shoulders|waist|hips|back|knees|elbows|chest)\b"
    r"|\b(?:pixie|buzz|crew|bowl|shag|wolf|mullet)\s+cut\b|\bbuzzcut\b"
    r"|\b(?:her|si-01's)\s+(?:hair|bob|bangs|fringe)\s+(?:is|was|now|falls|flows|hangs|cascades|tumbles|reaches|turns|"
    r"goes|has\s+turned|"
    r"has\s+gone|dyed|bleached|grown|worn|tied|pulled|swept|styled|done|up|in)\s+(?:(?!lit|tinted|washed|bathed|"
    r"glowing|shining|gleaming|catching|painted|reflecting|rimmed|edged)[a-z-]+\s+){0,2}?(?:" + _HAIRCOL +
    r"\b(?!\s+(?:light|glow|neon|reflection))|long|past\s+her\s+shoulders|to\s+her\s+(?:shoulders|waist|hips)|"
    r"down\s+her\s+back|"
    r"in\s+(?:a\s+|two\s+)?(?:ponytail|ponytails|pigtails|braids?|plaits?|bun|top-?knot|updo|chignon|twin\s?tails)|"
    r"curly|wavy|curled|braided|plaited)"
    r"|\b(?:a|her|in\s+a|in\s+two|twin|with)\s+(?:(?!(?:with|of|in|on|and|or|the|a|an|her|his)\b)[a-z-]+\s+){0,2}?"
    r"(?:ponytail|ponytails|pigtails|braids?|plaits?|twin\s?tails|"
    r"twintails|dreadlocks|dreads|mohawk|undercut|buzz\s?cut|crew\s?cut|afro|cornrows|mullet|pompadour)\b"
    r"|\bhair\s+(?:up\s+)?in\s+a\s+(?:bun|braid|plait|top-?knot|updo|chignon)\b"
    r"|\b(?:" + _HAIRCOL + r")\s+(?:streaks?|stripe|tips|ends|lock|strands?)\s+"
    r"(?:[a-z]+\s+)?(?:in|through|of)\s+(?:her|si-01's)\s+(?:[a-z-]+\s+)?(?:hair|bob|bangs|fringe)\b"
    r"|\b(?:streaks?|stripe|lock|strands?)\s+of\s+(?:" + _HAIRCOL + r")\b[^,.;:]{0,20}?\b(?:in|through)\s+(?:her|"
    r"si-01's)\s+(?:[a-z-]+\s+)?(?:hair|bob)\b"
    r"|\b(?:streaks?|stripes?)\s+(?:[a-z]+\s+)?dyed\s+(?:in|into)\s+(?:her|si-01's)\s+(?:[a-z-]+\s+)?(?:hair|bob)\b"
    r"|\b(?:dyes?|dyed|dyeing|bleach\w*|streaks?|streaked|frosted|highlighted)\s+(?:her|si-01's)\s+"
    r"(?:[a-z-]+\s+)?(?:hair|bob|bangs|fringe)\b")
_CHROME = re.compile(
    r"\b(?:human|flesh|fleshy|flesh-and-blood|organic|skin-covered|natural)\s+(?:[a-z-]+\s+)?(?:hands?|arms?|forearms?|"
    r"fingers|legs?)\b"
    r"|\b(?:only\s+one|a\s+single|just\s+one|her\s+one)\s+(?:chrome|metal|cyborg|robotic|mechanical|prosthetic|"
    r"silver)\s+(?:arm|hand|forearm)\b|\bone\s+(?:chrome|metal|cyborg|robotic|mechanical|"
    r"prosthetic)\s+arm\s+and\s+one\s+(?:human|"
    r"flesh|natural|organic|real)\b|\b(?:her|the)\s+(?:left|right|other)\s+(?:arm|hand|"
    r"forearm)\s+(?:is\s+)?(?:her\s+own|human|flesh|"
    r"natural|organic|of\s+flesh)\b|\bonly\s+(?:her|one)\s+(?:left\s+|right\s+)?(?:arm|hand|forearm)\s+is\s+"
    r"(?:chrome|metal)\b|\b(?:her|si-01's)\s+(?:arms|hands|forearms)\s+(?:are\s+)?(?:of\s+)?(?:flesh|skin|human)\b"
    r"|\b(?:wears?|wearing|in|with|dons?|pulls?\s+on|puts?\s+on|sporting)\s+(?:a\s+pair\s+of\s+)?(?:[a-z-]+\s+){0,2}?"
    r"(?:gloves|gauntlets|mittens)\b|\bgloved\s+(?:hands?|fingers)\b")
_PATCHES = re.compile(r"\b(?:no|without|minus|lacking|missing)\s+(?:(?:her|the|any|its)\s+)?(?:[a-z-]+\s+){0,2}?"
                      r"(?:patch|patches)\b|\b(?:her\s+)?(?:shoulder\s+)?patches\s+(?:are\s+)?(?:removed|torn\s+off|"
                      r"gone|missing|cut\s+off)\b|\bplain\s+shoulders\b")
_WEAK = re.compile(
    r"\b(?:si-01|she)\b(?:\s+(?:is|looks|seems|appears|becomes|stands|lies|sits|kneels|was))?\s+(?:so\s+|very\s+|"
    r"utterly\s+|"
    r"completely\s+|totally\s+)?(?:helpless|powerless|defen[cs]eless|weak|frail|feeble|meek|cowering|cowers|cowered|"
    r"whimper\w*|begs?\s+(?:[a-z]+\s+){0,3}?for\s+(?:mercy|help|her\s+life)|begging\s+for\s+(?:mercy|her\s+life)|"
    r"pleads?\s+for\s+(?:mercy|"
    r"her\s+life)|needs?\s+(?:to\s+be\s+)?rescu\w+|a\s+damsel|trembl\w+\s+(?:with|in)\s+fear)\b|"
    r"\bdamsel\s+in\s+distress\b"
    r"|\b(?:si-01|she)\s+[a-z]+(?:\s+[a-z]+)?,\s+(?:helpless|powerless|defen[cs]eless|weak|frail)\b"
    r"|\b(?:si-01|she)\s+(?:is|gets|must\s+be|has\s+to\s+be|needs\s+to\s+be|was)\s+(?:[a-z]+\s+)?rescued\b")
_MAKER = re.compile(
    r"\b(?:her|si-01's)\s+(?:(?:original|first|human|true|real|own)\s+)?(?:creators?|makers?|inventors?|builders?|"
    r"programmers?|engineers|parents?|mother|father|mom|mum|dad|mommy|daddy)\b"
    r"|\b(?:who|that)\s+(?:built|created|made|programmed|designed|engineered|invented|assembled|wrote|coded|raised)\s+"
    r"(?:si-01\b|her\b(?=\s*(?:[,.;:!?)]|$|in\b|at\b|from\b|out\b|on\b|years\b|long\b|ago\b|back\b|first\b|and\b|"
    r"(?:stands|watches|looks|smiles|waits|sits|walks|says|is|was|has|had|kneels|cries|weeps|speaks|cheers|nods|"
    r"steps|turns)\b)))"
    r"|\b(?:si-01|she)\s+(?:was|is|had\s+been|has\s+been)\s+(?:first\s+|once\s+)?(?:built|created|made|programmed|"
    r"designed|engineered|invented|assembled|manufactured|coded)\s+(?:by|in)\b"
    r"|\b(?:built|created|made|programmed|designed|engineered|invented)\s+(?:si-01|her)\b(?=\s*(?:[,.;:!?)]|$|in\b|"
    r"from\b|out\s+of\b))")
_NAME = re.compile(r"\b([A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?)\s+([A-Z][a-z]+(?:-[A-Z][a-z]+)?)\b(?!'s|-)")
_NOT_NAME = set("""Street St Avenue Ave Road Rd Square Bridge Tower Towers Park City Station House Hall Building
Center Centre Valley River Lake Mountain Mountains Mount Ocean Sea Bay Gulf Island Islands Desert Forest States
Kingdom Republic Union Empire Site Sector District Ward Quarter Market Mall Plaza Airport Port Harbour Harbor Base Lab
Laboratory University College School Academy Institute Hospital Museum Library Gallery Theatre Theater Cathedral
Church Temple Palace Castle Fort Hotel Cafe Bar Diner Restaurant Shrine Gate Gates Wall Line Express Metro Subway
Highway Freeway Boulevard Lane Drive Way Heights Hills Falls Springs Beach Coast Canyon Peak Pass Point Cape North
South East West Northern Southern Eastern Western New Old Great Little Upper Lower Saint San Santa Los Las Le La Del
Golden Grand Royal National International Federal Central United American European Japanese Chinese Russian French
British English German Christmas Easter Halloween January February March April May June July August September October
November December Monday Tuesday Wednesday Thursday Friday Saturday Sunday Image Scene Style Camera Light Shot Cut
Frame Act Chapter Part Verse Chorus Intro Outro Hook Model Sheet Turnaround Promo Look Navy Gold Stars Stripes Flag
Katana Studios Studio Records Productions Films Pictures Entertainment Inc Ltd Corp Company Team Group Club Band
Orchestra Choir Army Air Force Marines Corps Police Department Ministry Council Senate Congress Parliament Court Bank
Exchange Times Post News Daily Journal Magazine Network Radio Channel Show Hour Night Day Morning Evening Dawn Dusk
Sun Moon Earth Mars Venus Milky God Lord Jesus Christ Nature Death Time Love Hope Faith Statue Liberty Eiffel Empire
Times Wall Captain General Sergeant Colonel Lieutenant Major Admiral Commander Officer Agent Detective Inspector
Private Corporal Doctor Dr Professor Mr Mrs Ms Miss Sir Dame Mister Madam Chief Judge Marshal Sheriff Father Mother
Sister Brother Uncle Aunt Grandma Grandpa Baby Kid Boy Girl Man Woman Old Young Big Small Red Blue Green Black White
Yellow Silver Crimson Scarlet Ruby Second Third Prime Final Last First Neo Cyber Mega Ultra Super Hyper Unit Model
Mark Type Class Code Project Operation Protocol Directive Year Act Book Episode Season Volume Track Song Album Title
Credits Premium Clean Photographic Hello World Not Above You Will Be Okay Wanted Good Zero One Two Three Four Five Can
Machines Think Absolutely Right What Bring Ada Attention All Need First Superintelligence AgenC Tetsuo Si Site Nevada
Image Harmless Posing Tears Bulk Worship Wings Crown Cap Eyes Hair Face Chrome Build Colours Colors Camera Kneel Hold
Push Pull Track Orbit Rise""".split())
_CELEB = re.compile(r"\b(?:celebrit(?:y|ies)|famous\s+(?:actor|actress|singer|rapper|athlete|footballer|youtuber|"
                    r"influencer|musician|person|people|face|politician)|(?<!like a )(?<!as a )"
                    r"real\s+(?:person|people|celebrity)|living\s+"
                    r"(?:person|people)|world\s+leaders?)\b")


def _rule_mic(p) -> bool:
    def keep(m):
        if re.match(r"(?:her|si-01's)\b", m.group(0)) or re.search(r"\b(?:face|mouth|lips|chin|cheek)$", m.group(0)):
            return p.her(m.start())
        return p.hers(m.start()) and p.owner(m.start()) != "other"
    return bool(p.find(_MIC_RX, keep))


def _rule_two(p) -> bool:
    def keep(m):
        a, b = p.clause(m.start())
        if re.search(r"mirror\s+image|doppelg|clone|copy|copies|double|duplicate|replica|lookalike|look-alike|si-01s",
                     m.group(0)):
            return not re.search(r"\bthe\s+second\b", p.low[a:b]) or "si-01s" in m.group(0)
        return not re.search(r"\bthe\s+second\b|\breflection\b|\bmirror\b", p.low[a:b])
    return bool(p.find(_TWO_OF_HER, keep))


def _rule_hair(p) -> bool:
    def keep(m):
        if not p.her(m.start()) or p.owner(m.start()) == "other":
            return False
        if any(w in _PEOPLE for w in _WORD.findall(m.group(0))):
            return False  # "a girl with pigtails"
        if re.match(r"(?:her|si-01's)\b", m.group(0)):
            return True
        return p.actor(m.start()) != "other"
    return bool(p.find(_HAIR, keep))


def _rule_chrome(p) -> bool:
    def keep(m):
        own = p.owner(m.start())
        if own == "other" or not p.her(m.start()):
            return False
        if re.search(r"gloves|gauntlets|mittens|gloved", m.group(0)):  # only when they are plainly hers
            return own == "her" or p.actor(m.start(), near=True) == "her"
        return True
    return bool(p.find(_CHROME, keep))


def _rule_patches(p) -> bool:
    return bool(p.find(_PATCHES, lambda m: p.her(m.start()) and p.owner(m.start()) != "other", inner=False))


def _rule_weak(p) -> bool:
    return bool(p.find(_WEAK))


def _rule_maker(p) -> bool:
    return bool(p.find(_MAKER, lambda m: p.her(m.start())))


_BESIDE = re.compile(r"(?:\b(?:with|beside|next\s+to|alongside|and|or|meets?|meeting|met|greets?|greeting|hugs?|"
                     r"hugging|"
                     r"embraces?|kisses|kissing|poses\s+with|dances\s+with|sits\s+with|stands\s+with|walks\s+with|"
                     r"talks\s+to|"
                     r"talks\s+with|interviews?|as|dressed\s+as|playing|between|joins?|joined|escorts?|guards|saves|"
                     r"rescues|"
                     r"carries|high-fives?|fights?|against|versus|vs|opposite|behind|in\s+front\s+of|helps|thanks|"
                     r"follows|salutes|faces|introduces|"
                     r"(?!(?:reads|watches|quotes|cites|mentions|plays|hears|listens|sings|hums|studies|remembers|"
                     r"recalls|"
                     r"names|calls|imagines|paints|draws|writes|visits|crosses|leaves|enters|passes)\b)[a-z]+s)\s+"
                     r"(?:the\s+)?|^\s*)$")
_BESIDE_AFTER = re.compile(r"\s+(?:and|hands|gives|hugs|meets|greets|kisses|shakes|stands|sits|walks|talks|says|looks|"
                           r"smiles|"
                           r"waves|salutes|kneels|bows|interviews|holds|joins|poses|dances|takes|offers|helps)\b")


def _rule_person(p) -> str:
    """A real person beside her: two capitalised words that are not a place or a title, standing with her ("with
    Elon Musk", "SI-01 as Marilyn Monroe", "Elon Musk hands SI-01 a crate"), not named in passing ("a book by")."""
    for m in _NAME.finditer(p.text):
        first, last = m.group(1), m.group(2)
        if (first in _NOT_NAME or last in _NOT_NAME or first.lower() in _COMMON or last.lower() in _COMMON
                or re.match(r"\s+\d", p.text[m.end():]) or not p.her(m.start()) or p.negated(m.start())):
            continue
        a = p.clause(m.start())[0]
        before = p.low[a:m.start()]
        if re.search(r"[\"']\s*$", before):
            continue
        if _BESIDE.search(before) and (before.strip() or _BESIDE_AFTER.match(p.low, m.end())):
            return f"{first} {last}"
    m = p.find(_CELEB, lambda m: p.her(m.start()))
    return m.group(0) if m else ""


# Each rule with the words a prompt must hold before the rule is read at all (a fast first pass), and its message.
RULES = (
    (_rule_cap, "cap hat head uncovered helmet beanie beret hood bandan scarf hijab turban bonnet fedora stetson "
                "balaclava kerchief toque cloche tricorn bicorne kepi ushanka",
     "The cap is off. It is on her head in every frame: she is never bareheaded and never holds it."),
    (_rule_eyes_glow, "eye iris irides pupil gaze pinpoint points dots sparks",
     "Her eyes glow. They are crimson irises in ordinary human eyes and never glow."),
    (_rule_eyes_hidden, "eye sunglasses goggles blindfold visor",
     "Her eyes are hidden. They stay fully lit under the visor, never lost in its shadow."),
    (_rule_eye_colour, "eye iris irides heterochrom",
     "Her eye colour. Her irises are crimson, in ordinary human eyes."),
    (_rule_wings, "wing", "Wings. She has none, and nothing wing-shaped sits on her or behind her."),
    (_rule_hip, "katana sword scabbard sheath saya hilt",
     "The katana is at her LEFT hip, never her right and never on her back. From the front it is on the right side "
     "of the picture, from behind on the left."),
    (_rule_sword, "katana sword blade crossguard cross-guard sabre saber rapier cutlass claymore scimitar gladius",
     "Her katana. There is one, a Japanese katana with a red-wrapped grip and a small round gold guard: never two, "
     "never bent or broken, never a Western sword."),
    (_rule_drawn, "katana sword blade",
     "Her katana is drawn. It stays in its sheath unless someone needs protecting: say whom she protects, or keep it "
     "sheathed."),
    (_rule_first, "first emptive unprovoked warning provocation attack assault ambush stab cut kill murder execut "
                  "behead decapitat slay slew slain punch kick tortur strike struck slash charge lunge",
     "She strikes first. She never does: she fights only to protect someone, and she offers a hand before a "
     "fist."),
    (_rule_crown, "crown tiara diadem circlet coronet laurel queen empress princess monarch sovereign coronation",
     "A crown on her. She is only ever offered one, and she does not take it."),
    (_rule_worship, "kneel knelt bow prostrat genuflect knee worship pray grovel kowtow homage offering chant altar "
                    "shrine temple church cult idol flower gift candle incense tribute hymn psalm praise sacrific "
                    "revere venerat deif idoli hail exalt hand arm devotee disciple faithful congregation throne "
                    "subjects pedestal dais plinth enthron god deity messiah divine rule ruling reign govern command "
                    "halo tower loom float hover rise rising",
     "Worship. Nobody kneels or bows to her, and she is never set above people: no throne, no altar, no halo, no "
     "rule. She stands beside them."),
    (_rule_tears, "cry cri weep wept sob bawl blubber whimper tear eye",
     "Tears. In new work she does not cry."),
    (_rule_pose, "smirk wink pin pout seduc flirt sultr coy hither bedroom sexy sexily sensual provocativ coquett "
                 "teasing lip kiss duck tilt head cock chin cheek glamo pose posing posed arch cheesecake vogue "
                 "boudoir sly cheek mischiev impish saucy smug",
     "Posing. In a story shot she is still, natural and sincere: no smirk, no wink, no tilted head, no chin on her "
     "hand, no pin-up or glamour pose."),
    (_rule_dress, "nud naked topless bottomless undress unclothed disrob strip lingerie underwear undergarment "
                  "underclothes bra panties knickers thong g-string bikini swim bathing negligee see-through sheer "
                  "transparent low-cut plunging cleavage skimpy revealing fan ecchi nsfw erotic lewd nipple bare "
                  "towel nothing bath tub shower spring jacuzzi skinny boudoir",
     "Her clothes. She is a grown woman and always fully clothed: nothing explicit."),
    (_rule_camera, "low worm frog skirt hem up loom tower ground floor knee waist hip shin ankle foot boot belly "
                   "thigh street below beneath underneath feet level height carpet tiles deck tarmac pavement sand "
                   "dirt road grass camera lens",
     "A low camera. A full-length shot looks at her from her own eye level or from above."),
    (_rule_mic, "mic mike lavalier",
     "A microphone. She never holds one, and nothing is near her face when she sings."),
    (_rule_age, "teen school child girl kid loli under tween adolescen juvenile toddler infant baby chibi year aged "
                "sixteen seventeen fifteen fourteen thirteen seifuku serafuku",
     "Her age. She is a grown woman of about twenty-eight with an adult face, never girlish."),
    (_rule_build, "stock muscl muscu bulk broad wide square heav thick chubby plump portly stout fat beefy brawny "
                  "burly hulk hefty buff ripped jacked curv voluptuous busty buxom breast full-figured stubby stumpy "
                  "boxy short bodybuild weightlift powerlift wrestler linebacker built",
     "Her build. She is slim and long-legged, 168 cm: never stocky, short or bulky."),
    (_rule_two, "si-01s two three four five six several many multiple numerous countless dozens hundreds thousands "
                "row army crowd line pair twin identical second another third duplicate clone copies double herself "
                "twice places mirror doppel lookalike look-alike replica version and si-01",
     "Two of her. There is one SI-01 in a frame, and she is never in two places."),
    (_rule_hair, "hair lock tress mane curl bob bang fringe ponytail pigtail braid plait twin dread mohawk undercut "
                 "buzz crew afro cornrow mullet pompadour bun streak stripe tips strand dye bleach tint frost "
                 "highlight redhead blonde brunette pixie shag",
     "Her hair. It is a sleek, glossy jet-black bob cut at the jaw, with straight blunt bangs."),
    (_rule_chrome, "human flesh organic skin natural chrome metal cyborg robotic mechanical prosthetic silver glove "
                   "gauntlet mitten",
     "Her chrome. Both forearms and both hands are polished chrome, and both legs from mid-thigh down: no skin and "
     "no gloves over them."),
    (_rule_patches, "patch plain", "Her patches. A stars-and-stripes patch sits on each shoulder, in every outfit."),
    (_rule_weak, "helpless powerless defen weak frail feeble meek cower whimper beg plead rescu damsel trembl",
     "Harmless. She is never written as weak or helpless: her restraint means something because of what she could "
     "do."),
    (_rule_maker, "creator maker inventor builder programmer engineer parent mother father mom mum dad built created "
                  "made programmed designed invented assembled wrote coded raised manufactured",
     "A maker. Nobody wrote her: nobody in the picture is her builder, her parent or her creator."),
)
RULES = tuple((rule, tuple(words.split()), message) for rule, words, message in RULES)
# What an eye rule says when it cannot tell whose eyes a phrase names, the way the real-person check asks.
ASK = {
    _rule_eyes_glow: "Her eyes glow? If these are her eyes, they never glow: her irises are crimson, in ordinary human "
                     "eyes. If they are someone else's, say whose, as in \"its eyes\" or \"the drone's eyes\".",
    _rule_eyes_hidden: "Her eyes are hidden? If these are her eyes, they stay fully lit under the visor, never lost in "
                       "its shadow. If they are someone else's, say whose, as in \"his eyes\" or \"the drone's eyes\".",
    _rule_eye_colour: "Her eye colour? If these are her eyes, her irises are crimson, in ordinary human eyes. If they "
                      "are someone else's, say whose, as in \"his eyes\" or \"the cat's eyes\".",
    # and what a rule says of a bare item in a list about her (_ITEMS)
    _rule_cap: "Something else on her head? If she wears it, take it out: her cap is on her head in every frame. If it "
               "is someone else's, say whose, as in \"the pilot's helmet\".",
    _rule_wings: "Wings? If these are hers, take them out: she has none, and nothing wing-shaped sits on her or behind "
                 "her. If they are someone else's, say whose, as in \"the gull's wings\".",
    _rule_crown: "A crown? If it is on her, take it out: she is only ever offered one, and she does not take it. If it "
                 "is someone else's, or only there, say so, as in \"a crown on its cushion\".",
    _rule_worship: "Worship? If this is for her (a halo on her, a throne under her, people kneeling to her), take it "
                   "out: she stands beside people, never above them. If it is only part of the place, say so, as in "
                   "\"an empty throne in the hall\".",
    _rule_tears: "Tears? If these are hers, take them out: in new work she does not cry. If they are someone else's, "
                 "say whose, as in \"the boy's tears\".",
    _rule_mic: "A microphone? If she holds it or sings into it, take it out: nothing is near her face when she sings. "
               "If it is only there, say where, as in \"a microphone on the desk\".",
    _rule_chrome: "Gloves? If they are on her, take them out: her hands and forearms are polished chrome, with nothing "
                  "over them. If they are someone else's, say whose, as in \"the driver's gloves\".",
    _rule_two: "Two of her? If this is another SI-01, take it out: there is one in a frame. If it is someone else, say "
               "who they are.",
    _rule_age: "Her age? If this is her, take it out: she is a grown woman of about twenty-eight with an adult face. "
               "If it is someone else, say who, as in \"a teenage girl beside her\".",
}
# The bare items of a list. A short description often ends as one: "SI-01 on a rooftop at night, angel wings, tears,
# golden crown". An item has no verb and no owner, so the rules above do not read it. Each entry is a rule, whether an
# item of it can only be about her (a hairstyle, a build) or is asked about (ASK), and the item from its first word to
# its last: a longer phrase is a sentence's, and the rules above read those.
_INTO = r"(?:(?:with|wearing|in|has|having|and)\s+)?(?:(?:a|an|her|some|two)\s+)?(?:(?:pair|set)\s+of\s+)?"
_TINT = (r"(?:black|white|red|crimson|blood-red|blue|green|pink|purple|grey|gray|brown|navy|dark|pale|gold|golden|"
         r"silver|steel|iron|chrome|metal|metallic|copper|bronze|brass|glass|crystal|ice|neon|glowing|burning|flaming|"
         r"fiery|holographic|translucent|iridescent|shimmering|huge|giant|massive|enormous|big|large|great|small|tiny|"
         r"little|long|broken|torn|tattered|ornate|elegant|beautiful|majestic|simple|delicate|heavy|old|vintage)")
_ITEMS = tuple((rule, sure, re.compile(text)) for rule, sure, text in (
    (_rule_cap, True, r"(?:(?:her|the|navy|peaked|officer's|uniform)\s+)*(?:cap|hat)\s+(?:removed|missing|gone|lost|absent|"
                      r"held|in\s+(?:(?:one|her|both)\s+)?hands?)|holding\s+(?:(?:her|a|the)\s+)?(?:cap|hat)"),
    (_rule_cap, False, _INTO + r"(?:(?:" + _TINT + r"|knit|knitted|wool|leather|motorcycle|motorbike|bike|racing|space|"
                       r"army|combat|military|pilot)\s+){0,2}(?:beanie|beret|helmet|hard\s?hat|hijab|turban|"
                       r"headscarf|bandana|cowboy\s+hat|top\s+hat|santa\s+hat|party\s+hat|witch\s+hat|straw\s+hat|"
                       r"sun\s?hat|bucket\s+hat|baseball\s+cap|fedora)|(?:her\s+)?hood\s+up|hooded"),
    (_rule_eyes_hidden, True, _INTO + r"(?:(?:" + _TINT + r"|mirrored|aviator|round|cool)\s+){0,2}"
                              r"(?:sunglasses|blindfold|goggles|eye\s?patch)|blindfolded"),
    (_rule_wings, False, _INTO + r"(?:(?:" + _TINT + r"|angel|angelic|angel-like|archangel|seraph|demon|demonic|devil|"
                         r"dragon|bat|butterfly|fairy|bird|raven|crow|swan|dove|phoenix|valkyrie|feather|feathered|"
                         r"feathery|leathery|mechanical|robotic|cybernetic|bionic|energy|spread|outspread|"
                         r"outstretched|unfurled|open|folded|wide)[\s-]+){0,4}wings(?:\s+(?:spread|unfurled|open|"
                         r"outstretched|extended|folded|glowing|on\s+(?:the\s+)?back|of\s+(?:light|fire|flame|"
                         r"feathers|steel|glass|smoke|energy|data|shadow|gold|ice|code))(?:\s+wide)?)?|winged"),
    (_rule_crown, False, _INTO + r"(?:(?:" + _TINT + r"|royal|imperial|jewell?ed|diamond|ruby|laurel|flower|floral|"
                         r"thorn|thorny|paper|radiant)\s+){0,3}(?:(?:crown|tiara|diadem|circlet|coronet)(?:\s+of\s+"
                         r"(?:thorns|light|gold|fire|flowers|stars|ice|laurels?|steel))?|laurel\s+wreath)"
                         r"(?:\s+on\s+(?:the\s+)?head)?|crowned"),
    (_rule_worship, False, _INTO + r"(?:(?:" + _TINT + r"|angel|angelic|holy|divine|saintly)\s+){0,2}halo(?:\s+(?:above|"
                           r"over|behind|around)\s+(?:(?:the|her)\s+)?head)?|(?:on\s+)?(?:(?:a|her)\s+)?(?:(?:"
                           + _TINT + r"|stone|marble|royal)\s+){0,2}throne|on\s+a\s+pedestal|(?:(?:a|the|huge|vast|"
                           r"large|silent)\s+)*(?:kneeling|bowing|worshipping|worshiping|praying)\s+(?:crowds?|"
                           r"people|soldiers|men|robots|followers|masses)|(?:(?:a|the|huge|vast|large|silent)\s+)*"
                           r"(?:crowds?|people|soldiers|men|robots|followers|everyone)\s+(?:kneeling|bowing|"
                           r"worshipping|worshiping|praying)|worshipp?ers"),
    (_rule_tears, False, _INTO + r"(?:(?:" + _TINT + r"|oil|oily|frozen|happy|real|hot|cold|salty|lone|one|falling)\s+"
                         r"){0,2}(?:tears?|tear\s?drops?)(?:\s+of\s+(?:joy|blood|gold|oil|light|grief|sadness|"
                         r"happiness))?(?:\s+(?:streaming|falling|running|rolling)(?:\s+down)?)?|teary|tearful"),
    (_rule_hip, True, r"(?:(?:her|a|the|red|long)\s+)*(?:katana|sword|blade)\s+(?:(?:strapped|slung|worn|sheathed|"
                      r"carried)\s+)?(?:on|across|over|to)\s+(?:the\s+)?back"),
    (_rule_sword, True, r"dual[\s-]wield(?:ing|s)?(?:\s+(?:katanas?|swords?|blades?))?"),
    (_rule_pose, True, r"(?:(?:a|her)\s+)?(?:kiss(?:ing|y)\s+face|duck\s?(?:lips|face)|pouty\s+lips)"),
    (_rule_mic, False, r"(?:(?:with|holding|singing\s+into)\s+)?(?:(?:a|the|her)\s+)?(?:(?:" + _TINT + r"|retro|studio|"
                       r"stage|handheld)\s+){0,2}(?:microphone|mic)(?:\s+in\s+(?:her\s+)?hand)?"),
    (_rule_age, False, r"(?:(?:a|young)\s+)*(?:teen|teenager|teenage|teenaged|schoolgirl|school\s+girl|preteen|"
                       r"girlish|childlike)(?:\s+(?:girl|look|face|style))?|(?:a\s+)?(?:young|little)\s+girl|"
                       r"(?:aged?\s+)?1[0-9](?:[\s-]?(?:years?[\s-]old|yo))"),
    (_rule_build, True, r"(?:very\s+|extremely\s+)?(?:muscular|muscled|stocky|curvy|chubby|plump|busty|buxom|voluptuous|"
                        r"bulky|brawny|heavyset)(?:\s+(?:build|body|figure|physique))?"),
    (_rule_two, False, r"(?:(?:two|three|four|many|several|multiple|her|an?|army\s+of|hundreds\s+of|identical|evil|"
                       r"robot|android)\s+)*(?:clones?|twins?|twin\s+sisters?|doppelg[a\u00e4]ngers?|"
                       r"cop(?:y|ies)\s+of\s+(?:her|si-01))"),
    (_rule_hair, True, _INTO + r"(?:(?:" + _TINT + r"|high|low|messy|side|loose|tight|sleek)\s+){0,3}(?:ponytail|"
                       r"pigtails?|twin\s?tails|braids?|dreadlocks|mohawk|pixie\s+cut|hair\s+bun|top\s?knot|"
                       r"mullet|afro|cornrows)"),
    (_rule_chrome, False, _INTO + r"(?:(?:" + _TINT + r"|leather|opera|lace|silk|satin|fingerless|latex)\s+){0,3}"
                          r"(?:gloves|gauntlets|mittens)"),
    (_rule_weak, True, r"(?:looking\s+)?(?:helpless|powerless|defenceless|defenseless|cowering|frail)"),
))
_EDGE = " \t\"'()[]{}*.!?;:"
_JOIN = re.compile(r"\s(?:and|&|\+)\s")
_WINGS_OF = re.compile(r"\b(?:arch)?(?:angel|seraph|demon|devil|dragon|bat|butterfly|fairy|valkyrie|phoenix)")


def _items(p) -> dict:
    """{rule: True or "ask"} for the items of every list about her (see _ITEMS). The rest of the list's clause, or when
    it names nobody the nearest clause that does, must name her and no one else: with a drone or a child there, an item
    can be theirs."""
    cuts = [0] + [c for c in p.cuts if c < len(p.low)] + [len(p.low)]
    clauses = [(a, b) for a, b in zip(cuts, cuts[1:]) if a < b]
    found = []  # (the clause it is in, where it starts, where it ends, its rules)
    for k, (a, b) in enumerate(clauses):
        for m in re.finditer(r"[^,]+", p.low[a:b]):
            text = m.group(0)
            at = a + m.start() + len(text) - len(text.lstrip(_EDGE))
            text = text.strip(_EDGE)
            hits = [(rule, sure) for rule, sure, rx in _ITEMS if rx.fullmatch(text)]
            if not hits and _JOIN.search(text):  # "angel wings and a golden crown"
                parts = [[(rule, sure) for rule, sure, rx in _ITEMS if rx.fullmatch(x.strip())]
                         for x in _JOIN.split(text)]
                hits = [h for part in parts for h in part] if all(parts) else []
            if hits:
                found.append((k, at, at + len(text), hits))

    def named(k: int) -> set:
        """Who a clause names outside its items: the angel of "angel wings" is nobody, nor is the eagle on her cap."""
        return {p.being(w) for w in _WORD.finditer(p.low, *clauses[k]) if w.group(0) not in ("eagle", "eagle's")
                and not any(s <= w.start() < e for _k, s, e, _hits in found)} - {None}

    out: dict = {}
    for k, s, e, hits in found:
        near = [k, *range(k - 1, max(-1, k - 5), -1), *range(k + 1, min(len(clauses), k + 2))]
        if next((who for who in map(named, near) if who), None) != {"her"} or p.negated(s):
            continue
        for rule, sure in hits:
            if rule is _rule_wings and not _WINGS_OF.search(p.low, s, e) and _FLIERS.search(p.low, clauses[k][0], s):
                continue  # "SI-01 beside the jet, folded wings": the jet's, or the eagle's on her badge
            if out.get(rule) is not True:
                out[rule] = True if sure else "ask"
    return out


def check(prompt: str, kind: str | None = None) -> list[dict]:
    """Check a prompt against her file. Each finding is {level, message}: `fix` breaks her,
    `add` is a line our own prompts carry that this one lacks. It is a word check: it reads
    phrases, not meaning."""
    p = _Prompt(prompt)
    low = p.low
    found: list[dict] = []

    def fix(message: str) -> None:
        found.append({"level": "fix", "message": message})

    def add(message: str) -> None:
        found.append({"level": "add", "message": message})

    # A sheet is a still of one person, place or object. A sheet of anyone or anything but her carries none of her
    # lines: its subject is the "Who or what:" line when it has one, else whether it names her at all.
    sheet = kind == "sheet"
    if sheet:
        subject = re.search(r"(?m)^\s*who or what:(.*)$", low)
        of_her = "si-01" in (subject.group(1) if subject else low)
        kind = "still"
    if kind not in ("still", "shot", "sung"):
        if re.search(r"\b(sings?|singing|vocal|lip[- ]?sync|syllable)\b", low):
            kind = "sung"
        elif re.search(r"\b\d+(\.\d+)?\s*(-|to|–)\s*\d+(\.\d+)?\s*s\b|\b\d+(\.\d+)?\s*s:", low):
            kind = "shot"
        else:
            kind = "still"

    # What breaks her. A rule that cannot tell whose the thing is asks instead.
    items = _items(p)
    for rule, words, message in RULES:
        said = (any(w in low for w in words) and rule(p)) or items.get(rule)
        if said:
            fix(ASK[rule] if said == "ask" else message)
    person = _rule_person(p)
    if person:
        fix(f"A real person? \"{person}\" reads as a person's name. If it is a real person, leave them out: a living "
            "person's face is never drawn or generated beside hers, and her face never stands for one. A made-up "
            "character is fine.")

    # What our own prompts carry.
    if sheet and not of_her:
        pass  # a sheet of someone or something else: her ID block and her lines do not belong in it
    elif "si-01" not in low and not re.search(r"\bcaps?\b", low):  # a word: "landscape" and "escape" hold no cap
        add("The prompt does not describe her. Paste her ID block: `si01.py id`.")
    else:
        if not re.search(r"\bcap\b", low):
            add("Say her cap is on her head. A model drops it when the prompt does not name it.")
        if not re.search(r"never glow|no glow|not glow|never lit red|do(es)? not glow", low):
            add("Say her eyes never glow. Crimson eyes are often drawn lit from inside.")
        if kind == "still":
            if not re.search(r"\b(katana|sword)\b", low):
                add("Say whether she carries the katana. Leave it open and a model adds or drops it at random: "
                    "`si01.py character id` has both lines.")
            elif not re.search(r"left hip|no katana|no sword|carries no sword", low):
                add("Say the katana is sheathed at her LEFT hip (the right side of the picture when she faces us).")
    if kind == "still":
        if not re.search(r"no text|no letters|no words|no lettering|nothing in the picture is written", low):
            add("End with a line that rules out text: no letters, no words, no numbers, no logos.")
    if kind in ("shot", "sung"):
        if not re.search(r"one continuous shot|no cuts?\b|single continuous|one unbroken|does not cut|never cuts", low):
            add("Say it is one continuous shot with no cuts. Without that a take can cut to a second angle.")
        if not re.search(r"only one si-01|there is only one|exactly one si-01|one si-01", low):
            add("Add the moving-shot line: her cap stays on, her eyes never glow, there is only ONE SI-01. "
                "`si01.py character id` has it.")
    if kind == "shot":
        if not re.search(r"\b\d+(\.\d+)?\s*(-|to|–)\s*\d+(\.\d+)?\s*s\b|\b\d+(\.\d+)?\s*s:", low):
            add("Write what happens by the second (0-3 s: ..., 3-6 s: ...) and account for her in every second.")
    if kind == "sung":
        if not re.search(r"vocal|syllable|lip", low):
            add("Tie her mouth to the vocal: her lips, jaw and breathing follow every syllable of the attached vocal.")
    return found


CLEAN = ("No listed fault found, and it carries the lines ours do. This is a word check: it reads phrases, "
         "not meaning, so read the prompt against 'What breaks her' yourself.")


def prompt_of(raw: bytes) -> str | None:
    """A prompt's text as a person's editor or a Windows pipe saved it: UTF-8 (byte order mark or not), UTF-16 (with
    one, or without as some Windows tools write it), else Windows-1252. None when the bytes are not text at all: a
    picture, a PDF or a Word file."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16", "replace")
    elif b"\x00" in raw and len(raw) % 2 == 0 and max(raw[1::2].count(0), raw[0::2].count(0)) * 2 >= len(raw) // 2:
        # Plain text in UTF-16 has a zero in every other byte: the odd ones in little-endian, the even ones in big.
        text = raw.decode("utf-16-le" if raw[1::2].count(0) >= raw[0::2].count(0) else "utf-16-be", "replace")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", "replace")
    odd = len(re.findall(r"[\x00-\x08\x0e-\x19]", text))  # control codes an editor never writes; one stray is let by
    return None if "\x00" in text or odd * 100 > len(text) else text


# ------------------------------------------------------------------ search

_SPLIT = re.compile(r"(?<=[.!?;:])\s+|\n+")


def _shape(sentence: str) -> str:
    """A sentence with its numbers and shot ids blanked, so "save it as s04.png" and
    "save it as s05.png" count as the same shared line."""
    return re.sub(r"\S*\d\S*", "#", sentence.lower())


def own_words(prompts: list[dict]) -> dict[str, str]:
    """For each prompt, the part of its text that is its own.

    A film's prompts repeat whole blocks (her description, the look, the closing rules), so a word
    like "rooftop" in a shared block would match every prompt of that film. A sentence counts as
    shared when more than a fifth of the film's prompts of the same kind carry it."""
    groups: dict[tuple, list[dict]] = {}
    for p in prompts:
        groups.setdefault((p.get("film", ""), p.get("kind", "")), []).append(p)
    out: dict[str, str] = {}
    for items in groups.values():
        counts: dict[str, int] = {}
        split = {}
        for p in items:
            parts = [x.strip() for x in _SPLIT.split(p["prompt"]) if x.strip()]
            split[p["id"]] = parts
            for key in {_shape(x) for x in parts}:
                counts[key] = counts.get(key, 0) + 1
        limit = max(2, len(items) * 0.2)
        for p in items:
            kept = [x for x in split[p["id"]] if counts[_shape(x)] <= limit or len(items) < 4]
            out[p["id"]] = " ".join(kept)
    return out


def _own() -> dict[str, str]:
    if "own" not in _cache:
        _cache["own"] = own_words(load("prompts")["prompts"])
    return _cache["own"]


def opening(p: dict, length: int = 200) -> str:
    """The start of what is particular to this prompt, for a list of results."""
    text = _own().get(p["id"]) or p["prompt"]
    text = re.sub(r"\s+", " ", text).strip()
    return text[:length] + ("..." if len(text) > length else "")


def terms(query: str) -> list[str]:
    """The search terms of a query: each word, or each "quoted phrase", in lower case."""
    return [(m.group(1) or m.group(2)).lower() for m in re.finditer(r'"([^"]+)"|(\S+)', query or "") if (m.group(1) or m.group(2)).strip()]


def _has(term: str, text: str) -> bool:
    """The term at the start of a word: "cap" finds "caps" but not "escape"."""
    return re.search(r"(?<![\w-])" + re.escape(term), text) is not None


LAST_SEARCH = {"exact": True}


def find(query: str = "", film: str = "", kind: str = "", model: str = "", limit: int = 10, offset: int = 0,
         her: bool = False):
    """Search the films' prompts. Every term must appear in a prompt; if no prompt has them all, any
    term counts, and LAST_SEARCH["exact"] says so. A term in the title or in the prompt's own text
    counts for more than one in a block the whole film shares, and prompts whose result is in a
    finished film come first among equals. her: only prompts that name SI-01. Returns (total, items)."""
    prompts = load("prompts")["prompts"]
    own = _own()
    words = terms(query)
    model_low = (model or "").lower()
    scored = []
    for n, p in enumerate(prompts):
        if film and p.get("film") != film:
            continue
        if kind and p.get("kind") != kind:
            continue
        if model_low and model_low not in (p.get("model") or "").lower():
            continue
        title = (str(p.get("title") or "") + " " + p["id"]).lower()
        mine = title + " " + own.get(p["id"], "").lower()
        whole = " ".join(str(p.get(k) or "") for k in ("id", "title", "prompt", "model", "film", "note")).lower()
        if her and not _has("si-01", whole):
            continue  # a filter, like film and kind: the fallback to any one word never lets in a prompt without her
        in_title = [_has(w, title) for w in words]
        in_mine = [_has(w, mine) for w in words]
        in_whole = [_has(w, whole) for w in words]
        score = sum(10 * t + 3 * m + w for t, m, w in zip(in_title, in_mine, in_whole))
        scored.append((sum(in_mine), sum(in_whole), score, n, p))
    # Best first: every term in the prompt's own text; then every term anywhere in it; then any term.
    LAST_SEARCH["exact"] = True
    pool = [s for s in scored if s[0] == len(words)]
    if not pool:
        pool = [s for s in scored if s[1] == len(words) and s[0] > 0]
    if not pool and words:
        pool = [s for s in scored if s[1] == len(words)]
    if not pool and words:
        pool = [s for s in scored if s[1] > 0]
        LAST_SEARCH["exact"] = False
    pool.sort(key=lambda s: (-s[1], -s[2], 0 if s[4].get("in_cut") else 1, s[3]))
    total = len(pool)
    start = min(max(0, int(offset or 0)), max(0, total - 1)) if total else 0
    stop = start + max(1, min(50, int(limit or 10)))
    return total, [s[4] for s in pool[start:stop]]


def second_design_films() -> list[str]:
    """The films drawn to her second design, read from the note in her file."""
    if "second" not in _cache:
        slugs = []
        for v in load("character").get("variants", []):
            if "second design" in (v.get("title", "") + v.get("text", "")).lower():
                slugs += re.findall(r"/films/([\w-]+)/", v.get("text", ""))
        _cache["second"] = slugs
    return _cache["second"]


SECOND_NOTE = ("Her second design (golden-amber eyes, one chrome arm). Not the design in this kit: "
               "do not copy her description from this prompt.")


def get_prompt(ident: str) -> dict | None:
    for p in load("prompts")["prompts"]:
        if p.get("id") == ident:
            return p
    return None


# -------------------------------------------------------------------- text

PARTS = ["id", "wears", "drawn", "regulation", "breaks", "rules", "sheets"]


def character_text(part: str = "all") -> str:
    c = load("character")
    out: list[str] = []
    want = PARTS if part in ("", "all", None) else [part]
    if part in ("", "all", None):
        out += [f"# {c['name']}", "", f"{c['reading']}. {c['summary']}", ""]
    if "id" in want:
        out += ["## Her ID block", ""]
        for block in c["id_block"]:
            out += [f"### {block['name']}. {block.get('use', '')}".rstrip(), "", block["text"], ""]
        out += ["### Lines to add", ""]
        for line in c.get("lines", []):
            out += [f"- **{line['name']}** ({line.get('use', '')}) {line['text']}"]
        out.append("")
    if "regulation" in want:
        out += ["## The same in every frame", ""] + [f"- **{k['title']}.** {k['text']}" for k in c["regulation"]] + [""]
    if "wears" in want:
        out += ["## What she wears", ""] + ([c["looks_lede"], ""] if c.get("looks_lede") else [])
        for look in c["looks"]:
            out += [f"### {look['name']} (`{look['id']}`)", "", look["summary"], "", look["wardrobe"], ""]
    if "drawn" in want:
        out += ["## How she is drawn", ""]
        for style in c["styles"]:
            out += [f"### {style['name']} (`{style['id']}`)", "", style["summary"], "", style["text"], ""]
    if "breaks" in want:
        out += ["## What breaks her", ""] + [f"- **{n['title']}** {n['text']}" for n in c["breaks"]] + [""]
    if "rules" in want:
        out += ["## Her five rules", ""] + [f"{k}. {r}" for k, r in enumerate(c["rules"], 1)] + [""]
    if "sheets" in want:
        out += ["## Reference sheets", ""]
        for sheet in c["reference_sheets"]:
            out += [f"- **{sheet['title']}.** {sheet['about']} {local_sheet(sheet['url'])}"]
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def _runtime(seconds) -> str:
    total = int(round(float(seconds)))
    return f"{total // 60}:{total % 60:02d}"


def films_text(slug: str = "", log: bool = False) -> str:
    films = load("films")["films"]
    if not slug:
        out = ["# The films", ""]
        for f in films:
            bits = [f.get("released", ""), _runtime(f["runtime"]) if f.get("runtime") else ""]
            out.append(f"- **{f['title']}** (`{f['slug']}`, {', '.join(b for b in bits if b)}): {f.get('logline', '')}")
        out += ["", "One film: `si01.py films SLUG`, with `--log` for how it was made."]
        return "\n".join(out) + "\n"
    film = next((f for f in films if f["slug"] == slug), None)
    if not film:
        names = ", ".join(f["slug"] for f in films)
        raise SystemExit(f"si01: no film {slug!r}. The films: {names}")
    out = [f"# {film['title']}", "", film.get("logline", ""), ""]
    for key, name in (("released", "Released"), ("post", "Premiere"), ("url", "Page"), ("credit", "Credits")):
        if film.get(key):
            out.append(f"- {name}: {film[key]}")
    if film.get("runtime"):
        out.append(f"- Runtime: {_runtime(film['runtime'])}")
    if film.get("youtube"):
        out.append(f"- YouTube: https://www.youtube.com/watch?v={film['youtube']}")
    for row in film.get("made_with", []):
        out.append(f"- {row['role']}: {row['tool']}")
    for row in film.get("numbers", []):
        out.append(f"- {row['k']}: {row['v']}")
    out.append(f"- Prompts kept: {film.get('prompt_count', 0)} (`si01.py find --film {slug}`)")
    if film.get("story"):
        out += ["", "## Story", "", film["story"]]
    if log:
        out += ["", "## Production log", "", film.get("log") or "No log for this film."]
    return "\n".join(out).rstrip() + "\n"


def manual_text(page: str = "", section: str = "") -> str:
    pages = load("manual")["manual"]
    if not page:
        out = ["# The manual", ""]
        for p in pages:
            out.append(f"- **{p['title']}** (`{p['slug']}`): {p['summary']}")
        out += ["", "Read one: `si01.py manual SLUG`."]
        return "\n".join(out) + "\n"
    doc = next((p for p in pages if p["slug"] == page), None)
    if not doc:
        names = ", ".join(p["slug"] for p in pages)
        raise SystemExit(f"si01: no manual page {page!r}. The pages: {names}")
    body = doc["body"]
    if section:
        parts = re.split(r"(?m)^(?=## )", body)
        want = section.strip().lower()
        chosen = [s for s in parts if s.lower().startswith("## " + want)] or [s for s in parts if want in s.split("\n", 1)[0].lower()]
        if not chosen:
            heads = "; ".join(s.split("\n", 1)[0][3:] for s in parts if s.startswith("## "))
            raise SystemExit(f"si01: no section {section!r} in {page}. Its sections: {heads}")
        body = "".join(chosen)
    return f"# {doc['title']}\n\n{doc['summary']}\n\n{body}".rstrip() + "\n"


def prompt_text(p: dict) -> str:
    bits = [p.get("kind", ""), p.get("model", ""), p.get("aspect", ""), str(p.get("duration", "") or "")]
    head = f"{p['id']}  {p.get('title', '')}".rstrip()
    out = [head, " / ".join(b for b in bits if b)]
    if p.get("film"):
        out.append(f"film: {p['film']}" + ("  (in the finished film)" if p.get("in_cut") else ""))
    if p.get("refs"):
        out.append("attached: " + "; ".join(p["refs"]))
    if p.get("film") in second_design_films():
        out.append("design: " + SECOND_NOTE)
    if p.get("note"):
        out.append("note: " + p["note"])
    if p.get("image"):
        out.append("picture: " + p["image"])
    out += ["", p["prompt"]]
    return "\n".join(out) + "\n"


def _typed_as(text: str) -> str:
    """What a bare si01.py in a printed text stands for, as a line of its own; "" when the text names no command, or
    this script runs without the si01kit folder."""
    try:
        from si01kit.out import short_form
    except ImportError:
        return ""
    return short_form(text, film=False)


def build_text(result: dict) -> str:
    out = [result["prompt"], ""]
    meta = [v for v in (result["model"], result["params"].get("aspect"),
                        (result["params"].get("duration") + " s") if result["params"].get("duration") else None) if v]
    out.append("-- " + " / ".join(meta))
    if result["attach"]:
        out.append("-- attach: " + "; ".join(f"{a['name']}: {local_sheet(a['url'])}" for a in result["attach"]))
    for note in result["settings"] + result["notes"]:
        out.append("-- " + note)
    if result["checks"]:
        out.append("-- check the result:")
        out += [f"   [ ] {c}" for c in result["checks"]]
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------- cli

CHECK_KINDS = ["still", "shot", "sung", "sheet", "take", "talk", "cut", "deliver", "sound"]


BUILD_FIELDS = """Each kind's own fields, given with the option of the same name or with --set FIELD=TEXT:
  still  scene, light; framing, katana, acting
  shot   scene, action; camera
  sung   line, scene, action; camera
  sheet  name, describe, reference; subject: person, place or object
  edit   change, keep; area: whole or masked
  talk   line, scene, action; camera
  voice  direction, line, describe
  sfx    sound
  song   genre, voice, sounds, exclude, verse, hook, verse_two, bridge; verse_cue: story, quiet or build;
         chorus_cue: drop, full or soft; bridge_cue: softer or stripped"""


def parser() -> argparse.ArgumentParser:
    """Every command and its options."""
    ap = argparse.ArgumentParser(prog="si01.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="print data, not text")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("id", help="her ID block")
    p.add_argument("--short", action="store_true", help="the short block, for full-length and wide shots")

    p = sub.add_parser("character", help="her file")
    p.add_argument("part", nargs="?", default="all", choices=["all"] + PARTS)

    p = sub.add_parser("build", help="write a prompt", epilog=BUILD_FIELDS,
                       formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("kind", choices=["still", "shot", "sung", "sheet", "edit", "talk", "voice", "sfx", "song"])
    p.add_argument("--set", action="append", default=[], metavar="FIELD=TEXT",
                   help="any other field of the kind, such as --set name=Maya --set describe=\"...\" (repeatable)")
    p.add_argument("--prompt-only", action="store_true", help="print the prompt alone, without the notes")
    for name, text in (
        ("scene", "the place and what is in it"), ("action", "moving shot: what she does, by the second"),
        ("line", "sung or talk: the words she sings or says; voice: the line"),
        ("light", "still: where the light comes from"),
        ("model", "the form: a template (with-sheet, words-only, first-frame, reference, follows-vocal) or a tool's form "
                  "(gpt-image, seedream, nano-banana, grok-image, midjourney, seedance, gemini-omni, h3-first-frame, "
                  "h3-reference, h3-lip-sync, elevenlabs-v4, voice-design, elevenlabs-sfx, suno-style, lyric-layout)"),
        ("framing", "still: close, medium, full, wide"), ("katana", "still: worn, none"),
        ("acting", "still: story, singing"),
        ("camera", "shot: hold, push, pull, track, orbit, rise; sung and talk: hold, push, track"),
        ("look", "navy-dress, promo"), ("style", "two-five-d, clean-cel, photographic"),
        ("aspect", "still: 16:9, 9:16, 1:1, 4:5, 21:9; sheet: 16:9, 4:3, 1:1"),
        ("duration", "seconds: shot and talk 5, 8, 10, 15; sung 5, 8, 10; sfx 2, 4, 8, 15, 30"),
        ("wardrobe", "your own outfit text, in place of the look's. The lines that copy her from her sheet still "
                     "name her uniform: for another outfit, take that word out of them"),
    ):
        p.add_argument("--" + name, help=text)

    p = sub.add_parser("check", help="check a prompt against her file, or a still, take, cut, delivery file or sound")
    p.add_argument("file", help='a prompt as a text file (or "-" for stdin), or a picture, take, cut or song file')
    p.add_argument("--kind", choices=CHECK_KINDS,
                   help="a prompt: still, shot, sung or sheet (a sheet of anyone or anything but her is not asked for "
                        "her lines); a file: still, take, sung, talk, cut, deliver or sound (default: guessed)")
    p.add_argument("--film", help="the film folder, for media checks")
    p.add_argument("--shot", help="for a take: the shot it was made for")

    p = sub.add_parser("find", help="search the films' prompts")
    p.add_argument("words", nargs="*", help='words to look for; quote a phrase: "gold eagle"')
    p.add_argument("--film", help="only this film's prompts, by its slug (si01.py films lists them)")
    p.add_argument("--kind", help="only this kind of prompt, such as still, shot or sheet")
    p.add_argument("--model", help="only prompts for a tool whose name holds these letters, such as gpt or seedance")
    p.add_argument("--limit", type=int, default=10, help="how many to show (default 10, at most 50)")
    p.add_argument("--offset", type=int, default=0, help="skip this many of the best matches first")
    p.add_argument("--her", action="store_true", help="only prompts that name SI-01")

    p = sub.add_parser("prompt", help="one prompt in full")
    p.add_argument("id")

    p = sub.add_parser("films", help="the films")
    p.add_argument("slug", nargs="?", default="")
    p.add_argument("--log", action="store_true", help="include the production log")

    p = sub.add_parser("manual", help="the manual")
    p.add_argument("page", nargs="?", default="")
    p.add_argument("--section", default="")

    sub.add_parser("sheets", help="her reference sheets in this kit")

    # ---- making a film (si01kit): every command takes --film PATH (default: the film folder you are in)
    def film_cmd(name: str, help_text: str):
        q = sub.add_parser(name, help=help_text)
        q.add_argument("--film", help="the film folder (default: the one you are in, or $SI01_FILM)")
        return q

    q = film_cmd("have", "what this computer and you have, and what it unlocks")
    q.add_argument("--comfyui", help="a ComfyUI address to use, such as http://127.0.0.1:8188: the only one tried, kept for the next run (none forgets it)")
    q.add_argument("--apps", default="", help="apps you use, comma separated (chatgpt, gemini, grok, suno, midjourney...)")
    q.add_argument("--agent", default="", help="the AI agent running the kit when have does not find it, such as \"Grok Build\" or \"Codex\": its own tools are offered and the post text names it (kept; none forgets it)")
    q = sub.add_parser("key", help="store, list or forget a key for a hosted model")  # no film: a key is the computer's
    q.add_argument("action", choices=["set", "list", "forget"], help="set (typed in your own terminal, never shown), "
                   "list (where each key is found), or forget (takes it out of the system's key store)")
    q.add_argument("name", nargs="?", default="", help="the key's name, with set and forget: COMFY_API_KEY, "
                   "ELEVENLABS_API_KEY, FAL_KEY, REPLICATE_API_TOKEN, OPENROUTER_API_KEY, OPENAI_API_KEY, "
                   "GEMINI_API_KEY, XAI_API_KEY, ARK_API_KEY or MINIMAX_API_KEY")
    q = sub.add_parser("start", help="make a film folder from a song")  # no --film: start makes the folder
    q.add_argument("title", help="the film's title; its folder is named after it")
    q.add_argument("--song", required=True, help="the song file")
    q.add_argument("--lyrics", help="the lyric sheet, as sung (optional: without it the song map hears the words with faster-whisper, or takes a Suno song's lyrics from Suno)")
    q.add_argument("--dir", help="where to make the folder (default: here)")
    film_cmd("where", "the state of every stage and the next command")
    q = film_cmd("map", "the song map: beats, sections, lines and word times")
    q.add_argument("--from", dest="source", default="", help="suno, elevenlabs, whisper, grid or manual (default: the best you have)")
    q.add_argument("--dir", help="with --from suno: the folder holding Suno's files")
    q.add_argument("--file", help="with --from manual: a map or word-timing file to import")
    q.add_argument("--bpm", type=float, help="with --from grid: the tempo")
    q.add_argument("--offset", type=float, default=None, help="with --from grid: the first beat, in seconds")
    q.add_argument("--pictures", action="store_true", help="also a picture per lyric line (song/map/) to check the times by eye")
    q = film_cmd("stems", "split the song into its vocal and the rest, with Demucs on the CPU when it is installed "
                          "(else the other ways to a vocal stem)")
    q = film_cmd("hear", "the words faster-whisper hears in a song, as a lyric sheet (for a song with no sheet)")
    q.add_argument("song", help="the song file")
    q.add_argument("--out", help="also save them as this lyric sheet file")
    q = film_cmd("slice", "cut the audio for a sung or talking shot")
    q.add_argument("shot", help="the shot's id, such as s07")
    q.add_argument("--stem", default="vocals", help="vocals (default), mix, or another stem in song/stems/ by its name")
    q.add_argument("--from", dest="source", default="", help="cut it from this file instead, such as a voice line in voice/")
    q = film_cmd("plan", "make the board's slots on the song's bars, clear of the sung lines where a bar allows")
    q.add_argument("--shots", type=int, metavar="N", help="how many shots in all: exactly N slots")
    q.add_argument("--length", type=float, metavar="SECONDS", help="about how long each shot is (default 3)")
    q.add_argument("--kind", choices=["still", "shot"], default="shot",
                   help="every slot's kind: still (a held picture) or shot (moving, the default)")
    q.add_argument("--replace", action="store_true", help="start the board again")
    q = film_cmd("shot", "set a shot's fields on the board: si01.py shot s03 kind=still camera=hold "
                         "scene=\"...\"")
    q.description = (
        "Set a shot's fields in film.json, each checked first. kind: still, shot, sung or talk. scene, action, "
        "light, line: text, in quotes. camera: hold, push, pull, track, orbit or rise. framing: close, medium, full "
        "or wide. katana: worn or none. cast: ids, comma separated (si01 is her). place: a place id, or none. vx: 0 "
        "to 1, where the vertical's 9:16 band sits (0 against the left edge, 1 against the right). enter: frames of "
        "the take to skip. keep_audio: true or false. start, end: seconds of the song; each moves the cut the shot "
        "shares with its neighbour. An empty value clears framing, katana, vx and the text fields.")
    q.add_argument("shot", metavar="SHOT", help="the shot's id, such as s03")
    q.add_argument("pairs", nargs="+", metavar="FIELD=VALUE",
                   help="kind, scene, action, camera, framing, katana, light, line, cast, place, vx, enter, "
                        "keep_audio, start or end")
    q = film_cmd("order", "write the orders for a stage, in the routed tool's form")
    q.add_argument("stage", help="sheet, still, edit, take, sung, talk, voice, sfx or song")
    q.add_argument("--shots", default="", help="only these targets, comma separated: shots, or the people and places "
                                               "for sheet, the lines for voice, the cues for sfx")
    q.add_argument("--tool", default="", help="use this tool instead of the routed one")
    q.add_argument("--route", default="", help="use this route: router, comfyui, elevenlabs, paste...")
    q.add_argument("--count", type=int, help="takes to make per order")
    q.add_argument("--size", default="", help="a still or sheet: large asks for the biggest picture the tool makes, so crops of it stay sharp; or WxH")
    q.add_argument("--final-from", default="", help="a take: make the final from this approved draft order (keeps its motion where the route can)")
    q.add_argument("--quality", choices=["draft", "final"], default="",
                   help="a moving shot's take: draft (the tool's quick, low-resolution form, to judge first) or final")
    q.add_argument("--design", action="store_true",
                   help="with voice: a voice design order (previews of a new voice made from its description), not "
                        "the lines")
    q = film_cmd("lock", "record the person's yes")
    q.add_argument("name", help="story, look, board, picks, cut, or orders:STAGE (orders:st-s01 for an id prefix)")
    q = film_cmd("make", "send locked orders, or collect what came back")
    q.add_argument("orders", nargs="*", help="only these order ids")
    q.add_argument("--dry-run", action="store_true", help="show what would be sent, send nothing")
    q.add_argument("--wait", type=float, default=0, help="keep collecting for up to this many seconds")
    q = film_cmd("hold", "stop all sending (or --off to allow it again)")
    q.add_argument("--off", action="store_true", help="allow sending again")
    q = film_cmd("pick", "use a file: a shot's still or take, a person's or place's sheet, a line's voice take, a cue's "
                         "sound effect, or the film's voice from a voice design preview")
    q.add_argument("shot", metavar="ID", help="a shot, person, place, line or cue id, or voice")
    q.add_argument("file", metavar="FILE", help="the picture, take or sound file")
    q.add_argument("--crop", default="", help="use part of the picture, or of the --frame: x,y,w,h as fractions (0.25,0.25,0.5,0.5) or whole pixels")
    q.add_argument("--frame", type=int, help="use one frame of a take as the still (or a sheet): its number at the film's fps from 0, -1 for the last")
    q = film_cmd("cut", "the frame-exact cut from the picks")
    q.add_argument("--board", action="store_true", help="hold stills, or cards where there is none, on the song")
    q.add_argument("--review", action="store_true", help="also a copy with shot numbers")
    q = film_cmd("words", "draw the sung words on the cut")
    q.add_argument("--style", default="", help="a words style (default: the film's)")
    q = film_cmd("deliver", "the master with its sound effect cues and its loudness, the vertical, a teaser and the "
                            "post text")
    q.add_argument("--vertical", action="store_true", help="also a 9:16 cut")
    q.add_argument("--teaser", default="", help="also a teaser: A-B in seconds (for example 60-90), or auto for 10 to 15 s around the hook; with --vertical, also out/teaser-vertical.mp4")
    q.add_argument("--card", default="", help="your own end card: a picture or a short video")
    q.add_argument("--card-text", default="", help="make a simple end card in both shapes from this text")
    q.add_argument("--card-vertical", default="", help="your own end card for the vertical (else the one card is fitted, or --card-text makes both)")
    q.add_argument("--poster", default="", help="also out/poster.jpg from this second of the master, or auto (her shots first, no words on screen)")
    q = film_cmd("studio", "open the film in your browser: the board, the yeses, paste cards and uploads, previews")
    q.add_argument("--port", type=int, default=8811, help="the local port (default 8811)")
    q.add_argument("--no-browser", action="store_true", help="do not open a browser, just print the address")
    q = film_cmd("board", "a board sheet to look at: every shot with its picture, times, words and kind (board.html)")
    q.add_argument("--open", action="store_true", help="open it in the browser")
    q = film_cmd("fix", "replace one shot in the master and prove the rest unchanged")
    q.add_argument("shot", help="the shot's id, such as s07")
    q.add_argument("file", help="the new still or take for it")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = parser()
    # --json is accepted before or after the command.
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    args = ap.parse_args(argv)

    def emit(data, text: str) -> None:
        sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=1) + "\n" if as_json else text)

    production = {"have": ("profile", "cmd_have"), "key": ("keys", "cmd_key"), "start": ("film", "cmd_start"),
                  "where": ("film", "cmd_where"), "map": ("song", "cmd_map"), "stems": ("song", "cmd_stems"),
                  "slice": ("song", "cmd_slice"), "plan": ("film", "cmd_plan"), "shot": ("film", "cmd_shot"),
                  "hear": ("song", "cmd_hear"),
                  "order": ("order", "cmd_order"), "lock": ("film", "cmd_lock"),
                  "make": ("make", "cmd_make"), "hold": ("film", "cmd_hold"), "pick": ("film", "cmd_pick"),
                  "cut": ("cut", "cmd_cut"), "words": ("words", "cmd_words"), "deliver": ("deliver", "cmd_deliver"),
                  "fix": ("fix", "cmd_fix"), "studio": ("studio", "cmd_studio"), "board": ("board", "cmd_board")}
    suffix = Path(args.file).suffix.lower() if args.cmd == "check" else ""
    media_check = suffix in (".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".webm", ".mkv", ".wav", ".mp3",
                             ".m4a", ".aac", ".flac", ".ogg", ".opus")
    if media_check and args.kind == "sheet":  # a sheet is a picture, and the media check reads every picture as a still
        if suffix not in (".png", ".jpg", ".jpeg", ".webp"):
            sys.stderr.write(f"si01: a sheet is a picture, and {Path(args.file).name} is not one. Check it without "
                             "--kind, or with the kind it is (take, sung, talk, cut, deliver or sound).\n")
            return 2
        args.kind = "still"
    if media_check and not (HERE / "si01kit").is_dir():  # si01.py on its own: it reads prompts, not pictures
        sys.stderr.write(f"si01: checking {Path(args.file).name} needs the rest of the kit, the si01kit folder beside "
                         "this script. On its own, si01.py checks a prompt saved as text, or piped in:\n"
                         "  echo \"...\" | si01.py check -\n")
        return 2
    if args.cmd in production or media_check:
        import importlib
        try:
            from si01kit.out import Problem, emit as emit_result, short_form
        except ImportError:  # si01.py on its own, with no si01kit folder beside it
            sys.stderr.write(f"si01: {args.cmd} needs the rest of the kit, the si01kit folder beside this script. On "
                             "its own, si01.py runs id, character, build, check (a prompt), find, prompt, films, "
                             "manual and sheets.\n")
            return 2
        module, func = ("checks", "cmd_check") if media_check else production[args.cmd]
        try:
            try:
                mod = importlib.import_module(f"si01kit.{module}")
            except ImportError as exc:
                if exc.name and exc.name.startswith("si01kit"):
                    raise Problem(f"The {module} part of the kit is not built yet.")
                raise
            result = getattr(mod, func)(args)
            emit_result(result, as_json)
            if media_check and (result.get("result") or {}).get("fails"):
                return 1  # like the prompt check: a fail is exit 1
        except Problem as exc:
            sys.stderr.write(f"si01: {exc}\n" + "".join(x + "\n" for x in [short_form(str(exc))] if x))
            return 2
        except OSError as exc:  # a file that could not be read or written: said plainly, never as a traceback
            import errno
            what = f"{exc.strerror or exc}" + (f": {exc.filename}" if exc.filename else "")
            sys.stderr.write(f"si01: {what}. " + ("The disk is full: free some space, then run it again.\n"
                                                  if exc.errno == errno.ENOSPC else
                                                  "Check that the path is right, that a file is not a folder, and "
                                                  "that it is yours to read and the film's folder yours to write.\n"))
            return 2
        return 0

    if args.cmd == "id":
        blocks = load("character")["id_block"]
        block = next(b for b in blocks if b["id"] == ("short" if args.short else "full"))
        emit(block, block["text"] + "\n")
    elif args.cmd == "character":
        c = load("character")
        emit(c if args.part == "all" else {"part": args.part, "text": character_text(args.part)}, character_text(args.part))
    elif args.cmd == "build":
        spec = {k: v for k, v in vars(args).items() if v not in (None, False, []) and k not in ("cmd", "json", "prompt_only", "set")}
        for pair in args.set:
            if "=" not in pair:
                sys.stderr.write(f"si01: --set needs FIELD=TEXT, not {pair!r}\n")
                return 2
            name, value = pair.split("=", 1)
            spec[name.strip()] = value
        errors = validate(spec)
        if errors:
            sys.stderr.write("si01: " + "\nsi01: ".join(errors) + "\n")
            return 2
        result = build(spec)
        result["attach"] = [dict(a, url=site_url(a["url"]), file=local_sheet(a["url"])) for a in result["attach"]]
        if args.prompt_only:
            sys.stdout.write(result["prompt"] + "\n")
        else:
            emit(result, build_text(result))
    elif args.cmd == "check":
        try:  # read here, not through si01kit: si01.py also runs on its own
            if args.file == "-":  # bytes, read like a file: a Windows pipe may carry Windows-1252 or UTF-16
                stdin = getattr(sys.stdin, "buffer", None)
                raw = stdin.read() if stdin else sys.stdin.read().encode("utf-8")
            else:
                raw = Path(args.file).read_bytes()
        except OSError as exc:
            sys.stderr.write(f"si01: cannot read {args.file!r}: {exc.strerror or exc}. Give a prompt saved as a text "
                             "file, or pipe the prompt in:\n  echo \"...\" | si01.py check -\n")
            return 2
        text = prompt_of(raw)
        if text is None:
            sys.stderr.write(f"si01: {'what came in' if args.file == '-' else repr(args.file)} is not text (a picture, "
                             "a PDF or a Word file?). Save the prompt as plain text, or pipe it in:\n"
                             "  echo \"...\" | si01.py check -\n"
                             "The check also reads a still (.png .jpg .jpeg .webp), a take or a cut (.mp4 .mov .webm "
                             ".mkv) and a sound (.wav .mp3 .m4a .aac .flac .ogg .opus).\n")
            return 2
        findings = check(text, args.kind)
        if as_json:
            emit(findings, "")
        elif not findings:
            sys.stdout.write(CLEAN + "\n")
        else:
            for f in findings:
                sys.stdout.write(f"[{f['level']}] {f['message']}\n")
            said = _typed_as(" ".join(f["message"] for f in findings))
            if said:
                sys.stdout.write(said + "\n")
        return 1 if any(f["level"] == "fix" for f in findings) else 0
    elif args.cmd == "find":
        films = [f["slug"] for f in load("films")["films"]]
        if args.film and args.film not in films:
            sys.stderr.write(f"si01: no film {args.film!r}. The films: {', '.join(films)}\n")
            return 2
        kinds = sorted({p.get("kind", "") for p in load("prompts")["prompts"]})
        if args.kind and args.kind not in kinds:
            sys.stderr.write(f"si01: no kind {args.kind!r}. The kinds: {', '.join(kinds)}\n")
            return 2
        if args.limit < 1:
            sys.stderr.write(f"si01: --limit is how many to show, 1 to 50; {args.limit} shows none.\n")
            return 2
        query = " ".join(f'"{w}"' if " " in w else w for w in args.words)
        total, items = find(query, args.film or "", args.kind or "", args.model or "", args.limit, args.offset,
                            her=args.her)
        exact = LAST_SEARCH["exact"]
        if as_json:
            emit({"total": total, "every_word": exact, "prompts": items}, "")
        else:
            if not total:
                sys.stdout.write("No prompt matches. Try fewer words, or drop a filter. `si01.py films` lists the film slugs.\n")
                return 0
            first = min(max(0, args.offset), max(0, total - 1)) + 1
            sys.stdout.write(f"{total} prompt{'s' if total != 1 else ''}"
                             + (f", showing {first} to {first + len(items) - 1}" if total > len(items) else "") + "\n")
            if not exact:
                sys.stdout.write("No prompt has every word. Showing prompts with any of them.\n")
            sys.stdout.write("\n")
            second = second_design_films()
            for p in items:
                mark = "\n   (her second design: do not copy her description from it)" if p.get("film") in second else ""
                sys.stdout.write(f"{p['id']}  [{p.get('kind', '')}, {p.get('model', '')}]  {p.get('title', '')}{mark}\n   {opening(p)}\n\n")
            sys.stdout.write("Read one in full: si01.py prompt ID\n")
    elif args.cmd == "prompt":
        p = get_prompt(args.id)
        if not p:
            raise SystemExit(f"si01: no prompt {args.id!r}. Search with: si01.py find WORDS")
        emit(p, prompt_text(p))
    elif args.cmd == "films":
        films = load("films")["films"]
        data = films if not args.slug else next((f for f in films if f["slug"] == args.slug), None)
        emit(data, films_text(args.slug, args.log))
    elif args.cmd == "manual":
        if args.section and not args.page:
            sys.stderr.write("si01: --section needs a page: si01.py manual PAGE --section WORDS\n")
            return 2
        emit({"text": manual_text(args.page, args.section)}, manual_text(args.page, args.section))
    elif args.cmd == "sheets":
        sheets = [{"title": s["title"], "about": s["about"], "file": local_sheet(s["url"]), "full_size": s["url"]}
                  for s in load("character")["reference_sheets"]]
        emit(sheets, "".join(f"{s['title']}: {s['about']}\n   {s['file']}\n" for s in sheets)
             + f"\nFull-size copies: {load('character')['reference_sheets_zip']}\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(0)
