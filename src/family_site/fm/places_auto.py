"""Fill places.json when the route gains a town or country it doesn't know (ported from family-map/places_auto.py).

Only public town/country names are looked up (GeoNames, offline). Unresolved stops show at country level.
"""

import functools
import re
import unicodedata
import zipfile

from family_site.fm.geo import geonames_file

ISO = {"uk": "GB"}
ALIAS = {"dubai": "AE", "uae": "AE", "patagonia": "AR", "south korea": "KR", "korea": "KR", "usa": "US", "uk": "GB"}
COLOUR = {"AS": "#6f93a6", "OC": "#6b6a3a", "SA": "#5d7486", "NA": "#56743a", "EU": "#5c8c80", "AF": "#8a7552"}


def _a(s):
    return (
        unicodedata.normalize("NFKD", (s or "").replace("Đ", "D").replace("đ", "d"))
        .encode("ascii", "ignore")
        .decode()
        .lower()
        .strip()
    )


def _rows(cc):
    cc = ISO.get(cc, cc.upper())
    with zipfile.ZipFile(geonames_file(cc + ".zip")) as z:
        text = z.read(cc + ".txt").decode("utf-8")
    for line in text.splitlines():
        r = line.split("\t")
        if len(r) >= 18 and r[6] == "P":
            yield r


@functools.cache
def _towns(cc):
    """Every name in a country -> its biggest town (the capital first, then the earlier row), read once per run."""
    best = {}
    for n, r in enumerate(_rows(cc)):
        pop = int(r[14] or 0) + (10**8 if r[7] == "PPLC" else 0)
        town = (pop, -n, float(r[4]), float(r[5]), r[17])
        for name in {_a(r[1]), _a(r[2])} | {_a(x) for x in r[3].split(",")[:40]}:
            if name not in best or town > best[name]:
                best[name] = town
    return best


def find_town(name, cc):
    towns = _towns(cc)
    plain = _a(re.sub(r"\s*\(.*\)", "", name))
    found = [towns[n] for n in {_a(name), plain} if n in towns]
    if not found:  # "Phuket Old Town" is a part of Phuket that GeoNames doesn't list
        found = [towns[n] for n in {re.sub(r"\s+old (town|quarter|city)$", "", plain)} if n in towns]
    if not found:
        return None
    _, _, lat, lon, tz = max(found)
    return dict(lat=round(lat, 3), lon=round(lon, 3), tz=tz)


def find_country(leg):
    key = _a(leg)
    info = {}
    for line in geonames_file("countryInfo.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            continue
        r = line.split("\t")
        if len(r) > 8:
            info[r[0]] = (r[4], r[5], r[8])
    iso = (
        ALIAS.get(key)
        or next((c for c, v in info.items() if _a(v[0]) == key), None)
        or next((c for c, v in info.items() if _a(v[0]) in key), None)
    )
    if not iso:
        return None
    name, capital, cont = info[iso]
    t = find_town(capital, iso) or {}
    flag = "".join(chr(0x1F1E6 + ord(ch) - 65) for ch in iso)
    return dict(
        cc=iso.lower(),
        name=name,
        lat=t.get("lat"),
        lon=t.get("lon"),
        tz=t.get("tz", "UTC"),
        flag=flag,
        colour=COLOUR.get(cont, "#6f93a6"),
    )


def fill(P, route):
    """Mutates P; returns (changed, notes)."""
    changed, notes = False, []
    for s in route["stops"]:
        leg = s["leg"]
        if leg not in P["legs"]:
            try:
                c = find_country(leg)
            except Exception as e:
                c = None
                notes.append(f"lookup failed for {leg}: {e}")
            if c and c["lat"] is not None:
                P["legs"][leg] = dict(cc=c["cc"], lat=c["lat"], lon=c["lon"], line="", auto=True)
                P["countries"].setdefault(c["cc"], [c["name"], c["flag"], c["colour"], c["tz"]])
                changed = True
                notes.append("new country added automatically: {} ({})".format(leg, c["cc"]))
            else:
                notes.append(f"NEW COUNTRY NOT RESOLVED: {leg}")
    for s in route["stops"]:
        if s["key"] in P["stops"] or s["place"] in ("Night train", "Night bus") or s.get("firm") == "rough":
            continue
        if s["place"] == s["leg"] or s["place"].startswith(s["leg"]):
            continue
        cc = P["legs"].get(s["leg"], {}).get("cc")
        if not cc:
            continue
        try:
            t = find_town(s["place"], cc)
        except Exception as e:
            t = None
            notes.append("lookup failed for {}: {}".format(s["place"], e))
        if t:
            P["stops"][s["key"]] = dict(lat=t["lat"], lon=t["lon"], line="", auto=True)
            changed = True
            notes.append("new town added automatically: {}".format(s["place"]))
        else:
            notes.append("NEW TOWN NOT RESOLVED: {} ({})".format(s["place"], s["key"]))
    return changed, notes
