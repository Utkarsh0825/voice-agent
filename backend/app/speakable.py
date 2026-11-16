"""Turn written transit text into how a New Yorker would SAY it, before text-to-speech.
Only the spoken audio changes; the on-screen text stays as written.
Edit config/pronunciations.json to add or change words (no code changes needed)."""
from __future__ import annotations

import json
import re
from functools import lru_cache

from .llm import ROOT

DIGIT = "zero one two three four five six seven eight nine".split()
ORD_SUFFIX = {1: "st", 2: "nd", 3: "rd"}

DEFAULT_WORDS = {
    # acronyms spelled out letter by letter
    "OMNY": "O M N Y", "NYPD": "N Y P D", "FDNY": "F D N Y", "MTA": "M T A", "NYCT": "N Y C T", "EMS": "E M S",
    "JFK": "J F K", "LIRR": "L I R R", "ADA": "A D A", "AED": "A E D", "CPR": "C P R", "NYC": "N Y C", "ID": "I D",
    "SBS": "S B S", "PATH": "path", "LGA": "L G A", "EWR": "E W R", "ASAP": "A sap", "ETA": "E T A",
    # transit shorthand
    "Av": "Avenue", "Ave": "Avenue", "Blvd": "Boulevard", "Pkwy": "Parkway", "Sq": "Square", "Hts": "Heights",
    "Ctr": "Center", "Pl": "Place", "Jct": "Junction", "Rd": "Road", "Hwy": "Highway", "Bklyn": "Brooklyn",
    "Bx": "Bronx", "Mezz": "mezzanine", "approx": "about", "Avs": "Avenues", "Sts": "Streets", "Ln": "Lane",
    "Mt": "Mount", "Pk": "Park", "Tpke": "Turnpike",
    # NYC names the way New Yorkers say them
    "Houston": "Howston", "Throop": "Troop", "DeKalb": "dee Kab", "Kosciuszko": "Kozzy-osko",
    "Schermerhorn": "Skermer horn", "Cortelyou": "Kortel-you", "Dyckman": "Dike-man", "Mosholu": "Mo-shoe-loo",
    "Zerega": "Zuh-reega", "Wyckoff": "Why-koff", "Siclen": "Sicklen", "Rego": "Reego", "Cortlandt": "Cortland",
    "Buhre": "Burr", "Delancey": "Duh-lancy", "Hostos": "Hoss-toss", "Classon": "Class-un", "Ditmas": "Ditmus",
    "Tottenville": "Totten-ville", "Bowery": "Bow-ery", "Greenwich": "Grennitch", "Sutphin": "Sut-fin",
}
# numbers people say digit-by-digit
SPOKEN_CODES = {"911": "nine one one", "988": "nine eight eight", "311": "three one one", "511": "five one one",
                "411": "four one one", "211": "two one one"}


@lru_cache(maxsize=1)
def words() -> dict[str, str]:
    p = ROOT / "config" / "pronunciations.json"
    w = dict(DEFAULT_WORDS)
    if p.exists():
        w.update({k: v for k, v in json.loads(p.read_text()).items() if not k.startswith("_")})
    return w


def ordinal(n: int) -> str:
    suf = "th" if 10 <= n % 100 <= 20 else ORD_SUFFIX.get(n % 10, "th")
    return f"{n}{suf}"


def digits(s: str) -> str:
    return " ".join(DIGIT[int(c)] for c in s if c.isdigit())


def _phone(m: re.Match) -> str:
    groups = [g for g in m.groups() if g]
    return ", ".join(digits(g) for g in groups)


def _url(m: re.Match) -> str:
    parts = m.group(0).rstrip(".").split(".")
    w = words()
    out = []
    for p in parts:
        if p.lower() == "lostandfound":
            out.append("lost and found")
        elif p.upper() in w and p.upper() == p.upper() and len(p) <= 5 and p.lower() not in ("info", "com", "org", "gov", "nyc"):
            out.append(w[p.upper()])
        elif p.lower() in ("mta", "omny", "nyc", "jfk"):
            out.append(" ".join(p.upper()))
        else:
            out.append(p)
    return " dot ".join(out) + (" " if m.group(0).endswith(".") else "")


def _money(m: re.Match) -> str:
    dollars, cents = int(m.group(1).replace(",", "")), int(m.group(2) or 0)
    d = f"{dollars} dollar{'s' if dollars != 1 else ''}" if dollars else ""
    c = f"{cents} cent{'s' if cents != 1 else ''}" if cents else ""
    if d and c:
        return f"a dollar {cents}" if dollars == 1 else f"{dollars} dollars and {cents} cents"
    return d or c or "zero dollars"


def speakable(text: str) -> str:
    t = text
    # web addresses / emails
    t = re.sub(r"\b[\w-]+(?:\.[\w-]+)*\.(?:info|com|org|gov|net|nyc|ny\.us)\b\.?", _url, t, flags=re.I)
    # phone numbers: 877-789-6669, (877) 789 6669, 1-800-...
    t = re.sub(r"\b(?:1[-. ])?\(?(\d{3})\)?[-. ](\d{3})[-. ](\d{4})\b", _phone, t)
    # emergency/info short codes, only as standalone numbers
    t = re.sub(r"(?<![\d$.,])\b(911|988|311|511|411|211)\b(?![\d,.]\d)", lambda m: SPOKEN_CODES[m.group(1)], t)
    # money
    t = re.sub(r"\$(\d[\d,]*)(?:\.(\d{2}))?", _money, t)
    # street numbers: "42 St" → "42nd Street", "W 4 St" → "West 4th Street", "161 St" → "161st Street"
    t = re.sub(r"\b([EW])\.? (\d+)(?=\s+St\b)", lambda m: ("East " if m.group(1) == "E" else "West ") + m.group(2), t)
    t = re.sub(r"\b(\d{1,3})(?:st|nd|rd|th)?\s+(St|Av|Ave|Street|Avenue)\b\.?",
               lambda m: f"{ordinal(int(m.group(1)))} {'Street' if m.group(2).startswith('St') else 'Avenue'}", t)
    t = re.sub(r"\bSt\.?\s+(?=[A-Z][a-z])", "Saint ", t)          # St. Nicholas → Saint Nicholas
    t = re.sub(r"\bSt\b\.?", "Street", t)
    # train pairs and lines: "A/C" → "A and C", "4/5/6" → "4, 5 and 6"
    def _pair(m: re.Match) -> str:
        items = m.group(0).split("/")
        return ", ".join(items[:-1]) + " and " + items[-1]
    t = re.sub(r"\b[0-7A-Z](?:/[0-7A-Z]){1,4}\b", _pair, t)
    # codes like SF-105, PROC-SM-07: letters spelled, numbers read naturally
    t = re.sub(r"\b([A-Z]{2,5})-(\d{2,4})\b", lambda m: " ".join(m.group(1)) + " " + m.group(2), t)
    # dictionary words (case-sensitive acronyms, case-insensitive for OMNY variants like "Omny")
    w = words()
    t = re.sub(r"\bomny\b", w.get("OMNY", "O M N Y"), t, flags=re.I)
    for k, v in sorted(w.items(), key=lambda kv: -len(kv[0])):
        if k == "OMNY":
            continue
        t = re.sub(rf"(?<![\w.]){re.escape(k)}\b(?!\.\w)", v, t)
    t = t.replace("%", " percent").replace("&", " and ").replace(" w/ ", " with ")
    t = re.sub(r"\s{2,}", " ", t)
    return t.strip()
