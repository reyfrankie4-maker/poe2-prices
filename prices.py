#!/usr/bin/env python3
"""Writes prices.json for POE2 Armory: what uniques, runes, soul cores, lineage supports and so on cost now.

Runs once an hour on GitHub (see .github/workflows/prices.yml) or from cron. Needs nothing but Python 3.8+.
Source: poe.ninja's public economy pages, which ask for exactly this set-up: one place that asks them, an honest
name in the request, a pause between requests, and no copy of their site. See https://poe.ninja/docs/api

  python3 prices.py                         the current challenge league, softcore
  LEAGUE="HC Conquerors of Wraeclast" python3 prices.py
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

BASE = os.environ.get("NINJA", "https://poe.ninja/poe2/api/economy")
OUT = os.environ.get("OUT", "prices.json")
CONTACT = os.environ.get("CONTACT", "")  # your repository's address, so that poe.ninja can reach you
PAUSE = float(os.environ.get("PAUSE", "1.5"))
EXCHANGE = ["Currency", "Runes", "SoulCores", "Idols", "Abyss", "LineageSupportGems", "Delirium", "Verisium", "UncutGems", "Essences",
            "Forgemarks", "Ritual", "Breach",  # Forgemarks, omens and catalysts, for the Forge
            "Fragments", "Expedition"]  # keys to bosses, flux, logbooks
STASH = ["UniqueWeapons", "UniqueArmours", "UniqueAccessories", "UniqueCharms", "UniqueJewels", "UniqueFlasks", "UniqueSanctumRelics",
         "UniqueTablets", "PrecursorTablets"]


def get(path, **query):
    url = BASE + path + ("?" + urllib.parse.urlencode(query) if query else "")
    agent = "POE2-Armory-prices/1.0 (personal app, hourly" + ("; +" + CONTACT if CONTACT else "") + ")"
    req = urllib.request.Request(url, headers={"User-Agent": agent, "Accept": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None  # this kind of thing does not exist in this league
            if e.code in (401, 403):
                raise  # they said no: do not try again
            wait = e.headers.get("Retry-After") if e.headers else None
            time.sleep(min(120, int(wait)) if wait and wait.isdigit() else 10 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, ValueError):
            time.sleep(10 * (attempt + 1))
    raise RuntimeError("no usable answer for " + path + " " + str(query))


def pick_league():
    want = os.environ.get("LEAGUE", "").strip()
    names = [str(x.get("id") or x.get("name")) for x in get("/leagues") or []]
    if want:
        if want not in names:
            sys.exit("There is no league called " + want + ". Known: " + ", ".join(names))
        return want
    fixed = ("Standard", "Hardcore", "Early Access")
    for n in names:  # the newest challenge league comes first
        if n not in fixed and not n.startswith("HC "):
            return n
    return "Standard"


def number(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0 else None


def short(x):
    return float("%.4g" % x)


def build(league):
    things, uniques, rates, failed, spoilt = {}, {}, {}, [], {}
    for kind in EXCHANGE + STASH:
        path = "/stash/current/item/overview" if kind in STASH else "/exchange/current/overview"
        try:
            d = get(path, league=league, type=kind)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise
            failed.append(kind)
            continue
        except RuntimeError as e:
            print("skipped:", e)
            failed.append(kind)
            continue
        time.sleep(PAUSE)
        if not d:
            continue
        core = d.get("core") or {}
        if core.get("primary", "divine") != "divine":
            sys.exit("poe.ninja now counts in " + str(core.get("primary")) + ". This script has to be adapted first.")
        for k in ("exalted", "chaos"):
            if number((core.get("rates") or {}).get(k)):
                rates[k] = core["rates"][k]
        if kind == "PrecursorTablets":  # not unique: white ones by their name, blue and yellow ones with a word behind it
            for l in d.get("lines") or []:
                v, how = number(l.get("primaryValue")), str(l.get("variant") or "Normal")
                if v and l.get("name") and not l.get("corrupted"):
                    things[l["name"] + ("" if how == "Normal" else " (" + how + ")")] = short(v)
        elif kind in STASH:
            for l in d.get("lines") or []:
                v = number(l.get("primaryValue"))
                if v and l.get("name"):
                    row = [str(l.get("baseType") or ""), short(v), int(l.get("listingCount") or 0)]
                    here = spoilt if l.get("corrupted") else uniques  # some uniques are always corrupted, so they are kept aside
                    same = next((r for r in here.setdefault(l["name"], []) if r[0] == row[0]), None)
                    if same is None:
                        here[l["name"]].append(row)
                    elif row[1] < same[1]:  # two versions of one unique on the same base: the cheaper one counts
                        same[1:] = row[1:]
        else:
            names = {i.get("id"): i.get("name") for i in (d.get("items") or []) + (core.get("items") or [])}
            for l in d.get("lines") or []:
                v, n = number(l.get("primaryValue")), names.get(l.get("id"))
                if v and n:
                    things[n] = short(v)
    for n, rows in spoilt.items():  # only when there is no clean one
        uniques.setdefault(n, rows)
    if not number(rates.get("exalted")):
        raise RuntimeError("no exchange rate for the exalted orb")
    return {"v": 1, "source": "poe.ninja", "league": league, "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "rates": {k: short(v) for k, v in rates.items()}, "u": dict(sorted(uniques.items())), "x": dict(sorted(things.items()))}, failed


GAP, POINTS, CHEAP = 8, 21, 0.2  # one price point every 8 hours, a week of them, for things worth at least 0.2 Exalted Orbs


def history(new, old):
    """The prices of the last week in Exalted Orbs: {"t": [hours since 1970], "x": {name: [price at each time, 0 for none]}}."""
    ex, now = new["x"].get("Exalted Orb"), int(datetime.now(timezone.utc).timestamp() // 3600)
    h = (old or {}).get("h") if (old or {}).get("league") == new["league"] else None
    points = []
    if isinstance(h, dict) and isinstance(h.get("t"), list) and isinstance(h.get("x"), dict):
        for i, t in enumerate(h["t"]):
            if isinstance(t, int) and now - 24 * 8 < t < now:
                points.append((t, {n: l[i] for n, l in h["x"].items() if isinstance(l, list) and len(l) > i and number(l[i])}))
    if not number(ex):
        return h if points else None
    here = {n: short(v / ex) for n, v in new["x"].items() if n != "Exalted Orb" and v / ex >= CHEAP}
    if len(points) > 1 and points[-1][0] - points[-2][0] < GAP:  # the newest point moves along until it is far enough from the one before
        points.pop()
    points = (points + [(now, here)])[-POINTS:]
    names = sorted({n for _, p in points for n in p})
    return {"t": [t for t, _ in points], "x": {n: [p.get(n, 0) for _, p in points] for n in names}}


def main():
    league = pick_league()
    new, failed = build(league)
    old = None
    if os.path.exists(OUT):
        try:
            with open(OUT, encoding="utf-8") as f:
                old = json.load(f)
        except (OSError, ValueError):
            old = None
    if failed and isinstance(old, dict) and old.get("league") == league:  # keep yesterday's rows of a kind that could not be read
        for part in ("u", "x"):
            new[part] = dict(sorted({**(old.get(part) or {}), **new[part]}.items()))
    h = history(new, old if isinstance(old, dict) else None)
    if h:
        new["h"] = h
    if len(new["u"]) + len(new["x"]) < 20:
        sys.exit("Too little came back, so the old file stays.")
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(new, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)
    print(league + ":", len(new["u"]), "uniques,", len(new["x"]), "other things" + (", not read: " + ", ".join(failed) if failed else ""))


if __name__ == "__main__":
    main()
