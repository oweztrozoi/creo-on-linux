"""Index of Creo's commands: name, place in the user interface and explanation.

Creo ships names, places and help texts in files of its own. They belong to PTC, so the
index is read from the local installation on first use and stored only there.
"""
import difflib, glob, json, os, re, subprocess
import creo_core as k

DATA_FILE = k.DATA_DIR + "/commands.json"
VERSION = 4
# technical terms that Creo names differently from textbooks and other programs
ALIASES = {"pad": "Extrude", "extrusion": "Extrude", "boss": "Extrude", "extrude": "Extrude", "sweep": "Sweep", "loft": "Blend",
        "rounding": "Round", "rounded edge": "Round", "fillet": "Round", "edge radius": "Round", "bevel": "Chamfer", "chamfer": "Chamfer",
        "turn": "Revolve", "rotation": "Revolve", "revolve": "Revolve", "bore": "Hole", "drill": "Hole", "thread": "Hole",
        "hollow": "Shell", "thin wall": "Shell", "shell": "Shell", "pattern": "Pattern", "array": "Pattern", "mirror": "Mirror",
        "draft angle": "Draft", "mold draft": "Draft", "draft": "Draft", "rib": "Rib", "work plane": "Plane", "reference plane": "Plane",
        "mate": "Assemble", "insert component": "Assemble", "assemble": "Assemble", "weight": "Mass Properties",
        "mass": "Mass Properties", "calculate volume": "Mass Properties", "helix": "Helical Sweep", "spring": "Helical Sweep"}


def _read_labels(common_files):
    """Names and help texts from Creo's language files. They only exist if a language other than English is installed, and give every text in English first."""
    names, help_texts = {}, {}
    for f in glob.glob(common_files + "/**/compiled_resource/*_resources.dll", recursive=True) + glob.glob(common_files + "/**/text/*/ribbonui.txt", recursive=True):
        with open(f, "rb") as d:
            t = d.read().decode("utf-8", "replace")
        t = re.sub(r"(?i)<html>.*?(?:</div>|</html>)", "", t.replace("\\n", " "))  # some entries carry a whole help page in front of the text
        for ident, variant, en in re.findall(r"# \[\d+\] (\S+)\.(\w+)\r?\n([^\r\n]*)\r?\n[^\r\n]*\r?\n", t):
            m = re.search(r"(?:^|[|\\_.])(ProCmd\w+)$", ident)
            if m and variant == "HelpText" and len(en.strip()) > 8:
                help_texts.setdefault(m[1], en.strip())
            elif m and variant == "Label" and en.strip() and "<" not in en and len(en) < 60:
                names.setdefault(m[1], en.strip())
    return names, help_texts


def _read_tooltips(common_files):
    """{command: (name, place, help)} from the packed tooltip database"""
    try:
        with open(common_files + "/text/ribbon/PRO_tooltips_db.rbn", "rb") as d:
            raw_bytes = d.read()
    except OSError:
        return {}
    header = re.search(rb"#UitTooltipDB\n(?=\x1f\x9d)", raw_bytes)
    if not header:
        return {}
    payload = subprocess.run(["gzip", "-dc"], input=raw_bytes[header.end():], capture_output=True).stdout
    output = {}
    for part in re.split(rb"cmd\.(?=ProCmd|PMech)", payload)[1:]:
        s = [x.decode("utf-8", "replace") for x in part.split(b"\0")]
        location = next((x for x in s if re.search(r"(?i)\b(tab|group)\b.*>", x)), "")
        name = re.sub(r"[^\w /&()-]", "", s[2] if len(s) > 2 else "").strip()
        # the authors' notes are in there too; the help text is the last proper sentence
        sentences = [x for x in s[3:] if re.match(r"[A-Z][a-z]+ .{15,}\.$", x) and not re.search(r"(?i)\\n|image|illustrat|tooltip|please|existing", x)]
        output[s[0]] = ("" if name == "Internal" else name, re.sub(r"^[^A-Za-z]+", "", location).strip(), sentences[-1] if sentences else "")
    return output


def _location(text):
    parts = [t.strip(" .\t") for t in re.split(r"->|>", re.sub(r"^Part\s*>", "", text)) if t.strip()][:-1]
    return " > ".join(filter(None, (re.sub(r"(?i)\s*\b(tab|ribbon|group|dashboard|drop-?down|overflow|menu)\b", "", t).strip() for t in parts)))


def _own_list():
    """The checked list from this project; it takes precedence."""
    for p in (os.path.dirname(k.HERE) + "/tests/commands.tsv", k.BASE + "/tests/commands.tsv"):
        if os.path.exists(p):
            with open(p, encoding="utf-8") as d:
                return [z.rstrip("\n").split("\t") for z in d if z.strip() and not z.startswith("#")]
    return []


def build():
    common_files = max(glob.glob(k.PREFIX + "/drive_c/Program Files/PTC/Creo */Common Files"), default=None)
    all_items = {}
    if common_files:
        names, help_texts = _read_labels(common_files)
        for b, (name, location, help_text) in _read_tooltips(common_files).items():
            all_items[b] = {"id": b, "name": name or names.get(b) or b[6:], "location": _location(location)}
            if help_text:
                help_texts.setdefault(b, help_text)
        for b, name in names.items():
            all_items.setdefault(b, {"id": b, "name": name, "location": ""})
        for b, t in help_texts.items():
            all_items.setdefault(b, {"id": b, "name": b[6:], "location": ""})["help"] = t
    for mode, b, name, location, *_ in _own_list():
        e = all_items.setdefault(b, {"id": b})
        if not e.get("checked"):
            e.update(name=name, location=location, mode=mode, checked=True)
    os.makedirs(k.DATA_DIR, exist_ok=True)
    with open(DATA_FILE, "w", encoding="utf-8") as d:
        json.dump({"version": VERSION, "commands": list(all_items.values())}, d, ensure_ascii=False)
    return list(all_items.values())


_all_items = None


def all_items():
    global _all_items
    if _all_items is None:
        try:
            with open(DATA_FILE, encoding="utf-8") as d:
                j = json.load(d)
            _all_items = j["commands"] if j.get("version") == VERSION else build()
        except (OSError, ValueError):
            _all_items = build()
    return _all_items


def by_id(b):
    return next((e for e in all_items() if e["id"] == b), None)


def name(b):
    e = by_id(b)
    return e["name"] if e else re.sub(r"^ProCmd", "", b)


def lookup(text, num=8, mode=None):
    """Commands for a search term, best first"""
    tgt = k.simplify(text)
    alias = next((v for s, v in ALIASES.items() if k.simplify(s) == tgt), None)
    ranking = []
    for e in all_items():
        if mode and e.get("mode") not in (None, mode):
            continue
        w = 0
        for term in filter(None, (tgt, k.simplify(alias) if alias else None)):
            for field, weight in ((e["name"], 1.0), (e["id"][6:], 0.9)):
                f = k.simplify(field)
                if not f:
                    continue
                q = 1.0 if f == term else 0.9 if f.startswith(term) else 0.8 if len(term) > 3 and term in f else difflib.SequenceMatcher(None, term, f).ratio() * 0.85
                w = max(w, q * weight)
        if w < 0.75 and len(tgt) > 4 and tgt in k.simplify(e.get("help") or ""):
            w = 0.75
        if w >= 0.62:
            ranking.append((w + (0.03 if e.get("checked") else 0) + (0.01 if e.get("location") else 0), e))
    ranking.sort(key=lambda x: -x[0])
    return [e for _, e in ranking[:num]]
