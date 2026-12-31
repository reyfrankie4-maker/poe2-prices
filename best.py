#!/usr/bin/env python3
"""best.json: what the best players wear, for the page "The best players" in POE2 Armory.

  python3 best.py CORPUS_DIR OUT.json          read a copy that is already there
  python3 best.py --fetch WORK_DIR OUT.json    get the newest copy with git first

Source: https://github.com/pobredux/corpus-public (CC BY 4.0). It has no account or character names, and none are written here.
Only the standard library is used. best_nodes.json must lie next to this file."""
import datetime, json, os, re, subprocess, sys
import xml.etree.ElementTree as ET
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = "https://github.com/pobredux/corpus-public"
DATED = re.compile(r"^\d{4}-\d\d-\d\d$"); LOW = 85; SNAPS = 2
SLOTS = {"Weapon 1": "w", "Weapon 2": "o", "Helmet": "g", "Body Armour": "g", "Gloves": "g", "Boots": "g", "Amulet": "g", "Ring 1": "g", "Ring 2": "g", "Belt": "g",
         "Weapon 1 Swap": "x", "Weapon 2 Swap": "x", "Weapon 1 Set 3": "x", "Weapon 2 Set 3": "x"}

def fetch(work):
    """only the last snapshots of the newest league are downloaded"""
    d = os.path.join(work, "corpus"); g = lambda *a: subprocess.run(["git", *a], check=True, timeout=900, capture_output=True, text=True).stdout
    g("clone", "-q", "--depth", "1", "--filter=blob:none", "--no-checkout", REPO, d)
    all_ = [x.split("/") for x in g("-C", d, "ls-tree", "-r", "-d", "--name-only", "HEAD", "poe2/").split("\n")]; by = {}
    for x in all_:
        if len(x) == 3 and DATED.match(x[2]) and re.match(r"^[a-z0-9-]+$", x[1]): by.setdefault(x[1], []).append(x[2])
    if not by: raise SystemExit("no dated snapshot found")
    l = max(by, key=lambda k: max(by[k])); want = sorted(by[l])[-SNAPS:]
    g("-C", d, "sparse-checkout", "set", "--no-cone", *["/poe2/%s/%s/" % (l, x) for x in want]); g("-C", d, "checkout", "-q")
    return d

def newest(root):
    """the league with the newest dated snapshot, and its last snapshots"""
    base = os.path.join(root, "poe2"); best = None
    for l in sorted(os.listdir(base)):
        s = sorted(x for x in os.listdir(os.path.join(base, l)) if DATED.match(x) and os.path.isfile(os.path.join(base, l, x, "index.json")))
        if s and (best is None or s[-1] > best[1][-1]): best = (l, s)
    if not best: raise SystemExit("no dated snapshot found")
    return best[0], best[1][-SNAPS:][::-1]

def item(txt):
    """rarity, name, base, unique id of one item"""
    l = [x.strip() for x in (txt or "").strip().split("\n")]
    r = l[0].replace("Rarity:", "").strip().upper() if l else ""; uid = re.search(r"Unique ID: (\w+)", txt or "")
    if r in ("UNIQUE", "RELIC", "RARE"): return r, l[1] if len(l) > 1 else "", l[2] if len(l) > 2 else "", uid and uid[1]
    return r, l[1] if len(l) > 1 else "", l[1] if len(l) > 1 else "", uid and uid[1]

JEWEL = ("Ruby", "Emerald", "Sapphire", "Diamond", "Timeless Jewel", "Time-Lost Diamond", "Time-Lost Ruby", "Time-Lost Emerald", "Time-Lost Sapphire")
HEAD = re.compile(r"^(?:Rarity|Unique ID|Item Level|LevelReq|Limited to|Implicits|Radius|Catalyst|CatalystQuality|Quality|Sockets|Rune|Variant|Selected Variant|League|Source|Corrupted|Sanctified|Mirrored)\b(?::|$)")

def lines(txt):
    """what a unique jewel says. A number that is not a range is written as #, with its value beside it"""
    out = []
    for l in (txt or "").strip().split("\n")[3:]:
        pre = "_prefix" in l; l = re.sub(r"\{[^}]*\}", "", l).strip()
        if not l or HEAD.match(l): continue
        if out and re.match(r"^[a-z]", l): out[-1][0] += " " + l; continue
        v = re.findall(r"\d+(?:\.\d+)?", l) if "(" not in l else []
        out.append([re.sub(r"\d+(?:\.\d+)?", "#", l) if len(v) == 1 else l, float(v[0]) if len(v) == 1 else None, pre])
    return out

def attr(e, k, d=""): v = e.get(k); return d if v is None or v == "nil" else v

def player(path, nodes):
    t = ET.parse(path).getroot(); items = {i.get("id"): item(i.text) for i in t.iter("Item")}; text = {i.get("id"): i.text for i in t.iter("Item")}; I = t.find("Items"); T = t.find("Tree"); S = t.find("Skills"); B = t.find("Build")
    act = attr(I, "activeItemSet", "1"); st = next((s for s in I.findall("ItemSet") if s.get("id") == act), I.find("ItemSet"))
    o = {"u": [], "w": [], "l": [], "ids": {x[3] for x in items.values() if x[3]}, "s": [], "b": [], "n": [], "x": []}
    for s in (st if st is not None else I).findall("Slot"):
        n, x = s.get("name", ""), items.get(s.get("itemId", "0"))
        if not x: continue
        if re.match(r"(Arm|Leg) \d$", n): o["l"].append(x[1]); continue
        k = SLOTS.get(n)
        if k and k != "x" and x[0] in ("UNIQUE", "RELIC") and x[1] not in o["u"]: o["u"].append(x[1])
        if k == "x" and x[0] in ("UNIQUE", "RELIC") and x[1] not in o["x"]: o["x"].append(x[1])
        if k in ("w", "o"): o["w"].append(x[2])
    o["j"] = []                                                  # unique jewels sit in the tree, not in a place
    for k, x in items.items():
        if x[0] in ("UNIQUE", "RELIC") and x[2] in JEWEL and x[1] not in o["u"]: o["u"].append(x[1]); o["j"].append([x[1], lines(text[k])])
    sp = T.findall("Spec"); a = int(attr(T, "activeSpec", "1")) - 1; sp = sp[a] if 0 <= a < len(sp) else sp[0]
    o["n"] = sorted({int(x) for x in sp.get("nodes", "").split(",") if x.isdigit()} & nodes)
    ss = S.findall("SkillSet"); a = attr(S, "activeSkillSet", "1"); ss = next((x for x in ss if x.get("id") == a), ss[0] if ss else S)
    for g in ss.findall("Skill"):
        if g.get("enabled") == "false": continue
        L = [x for x in g.findall("Gem") if x.get("enabled") != "false" and x.get("nameSpec")]; sup = [x for x in L if "SupportGem" in (x.get("gemId") or "")]; main = [x for x in L if x not in sup]
        if not main: continue
        n = main[0].get("nameSpec")
        if g.get("source") and not sup: continue                 # given by an item or the tree, nothing was chosen
        if len(sup) >= 3: o["s"].append([n] + [x.get("nameSpec") for x in sup][:6])
        else: o["b"].append(n)
    return o

def main(a):
    if len(a) != 3 and not (len(a) == 2): raise SystemExit(__doc__)
    root, out = (fetch(a[1]), a[2]) if a[0] == "--fetch" else (a[0], a[1])
    nodes = set(json.load(open(os.path.join(HERE, "best_nodes.json")))); league, snaps = newest(root)
    D = {k: [] for k in "auwgslj"}; val = {}; first = set(); at = {k: {} for k in D}; P = []; seen = []; bad = 0
    def ix(k, v):
        if v not in at[k]: at[k][v] = len(D[k]); D[k].append(v)
        return at[k][v]
    for s in snaps:
        d = os.path.join(root, "poe2", league, s); j = json.load(open(os.path.join(d, "index.json"), encoding="utf-8"))
        for b in (j if isinstance(j, list) else j["builds"]):
            if b.get("level", 0) < LOW or not b.get("ascendancy") or b["ascendancy"] == "None" or b.get("gear", "full") != "full" or b.get("duplicateOf"): continue
            if not re.match(r"^[0-9a-f]{6,40}$", str(b.get("id"))): continue
            try: o = player(os.path.join(d, "builds", b["id"] + ".xml"), nodes)
            except Exception: bad += 1; continue
            if any(len(o["ids"] & z) >= 3 for z in seen): continue   # the same player in both snapshots: the newer one counts
            if o["ids"]: seen.append(o["ids"])
            J = []
            for u, L in o["j"]:
                J.append([ix("u", u)])
                for l, v, pre in L[:6]:
                    J[-1].append(ix("j", l))
                    if pre: first.add(at["j"][l])
                    if v is not None: val.setdefault(l, []).append(v)
            t = b.get("stats", {}); n = lambda k: int(round(t.get(k) or 0))
            P.append([ix("a", b["ascendancy"]), b["level"], ["SC", "HC", "SSF"].index(b["leagueType"]) if b.get("leagueType") in ("SC", "HC", "SSF") else 0, [ix("u", x) for x in o["u"]], [ix("w", x) for x in o["w"]],
                      [[ix("g", x[0])] + [ix("s", y) for y in x[1:]] for x in o["s"]], [ix("g", x) for x in dict.fromkeys(o["b"])], [ix("l", x) for x in o["l"]], o["n"], n("Life"), n("EnergyShield"), n("Armour"), n("Evasion"), J, [ix("u", x) for x in o["x"] if x not in o["u"]]])
    if len(P) < 100: raise SystemExit("only %d players: something is wrong, nothing written" % len(P))
    mid = lambda l: ("%g" % sorted(val[l])[len(val[l]) // 2]) if l in val else ""
    D["j"] = [l.replace("#", mid(l)) for l in D["j"]]
    r = {"v": 1, "at": snaps[0], "from": snaps[-1], "league": league, "src": "pobredux/corpus-public, CC BY 4.0", "made": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **D, "jp": sorted(first), "p": P}
    tmp = out + ".part"; open(tmp, "w", encoding="utf-8").write(json.dumps(r, ensure_ascii=False, separators=(",", ":"))); os.replace(tmp, out)
    print(len(P), "players,", len(D["u"]), "uniques,", bad, "not readable,", os.path.getsize(out), "bytes,", league, " ".join(snaps))
if __name__ == "__main__": main(sys.argv[1:])
