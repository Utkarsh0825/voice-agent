"""Randomized, respectful NYC customer personas. Diversity comes from names, neighborhoods, ages, jobs,
languages and speaking styles — never from stereotypes. Each persona gets a matching voice."""
from __future__ import annotations

import random

FIRST = {
    "female": ["Maria", "Keisha", "Mei", "Priya", "Fatima", "Sarah", "Olga", "Ana", "Tanisha", "Yuki", "Nadia", "Rosa",
               "Aisha", "Emily", "Guadalupe", "Shanice", "Ji-woo", "Esther", "Farida", "Chloe", "Marisol", "Svetlana"],
    "male": ["Jose", "Darnell", "Wei", "Arjun", "Mohammed", "David", "Dmitri", "Luis", "Malik", "Kenji", "Omar", "Carlos",
             "Tyrone", "Michael", "Rafael", "Kwame", "Min-jun", "Yosef", "Rahim", "Liam", "Andre", "Sergei"],
}
LAST = ["Rodriguez", "Johnson", "Chen", "Patel", "Hassan", "Cohen", "Ivanova", "Santos", "Williams", "Tanaka", "Okafor",
        "Morales", "Brown", "Kim", "Rahman", "O'Brien", "Nguyen", "Jean-Baptiste", "Gonzalez", "Levy", "Diallo", "Russo"]
HOODS = ["Washington Heights", "Bed-Stuy", "Flushing", "Jackson Heights", "Brighton Beach", "the South Bronx", "Astoria",
         "Harlem", "Sunset Park", "Crown Heights", "the Lower East Side", "Staten Island", "Ridgewood", "Jamaica, Queens",
         "Park Slope", "Inwood", "Fordham", "Corona", "Williamsburg", "Canarsie"]
JOBS = ["nurse", "construction worker", "college student", "retired teacher", "line cook", "accountant", "home health aide",
        "delivery rider", "barista", "software developer", "security guard", "hairdresser", "bus mechanic", "paralegal",
        "high school student", "small business owner", "musician", "hotel housekeeper"]
VISITOR_FROM = ["London", "Ohio", "Toronto", "Texas", "Sydney", "Manchester"]
MOODS = {
    "calm": "calm and polite, but you still want a precise answer",
    "rushed": "rushed and impatient, short sentences",
    "confused": "confused and unsure, you ask for things to be explained simply",
    "frustrated": "frustrated and blunt, a little sarcastic but never abusive",
    "panicked": "panicked, breathless, short urgent sentences",
    "angry": "angry and loud, demanding, but no slurs, threats or strong profanity",
    "in_shock": "in shock, shaky, sometimes trailing off",
}
EMERGENCY_MOODS = ["panicked", "in_shock", "panicked", "frustrated"]
NORMAL_MOODS = ["calm", "rushed", "confused", "frustrated", "angry", "calm", "rushed"]
STYLES = [
    "classic New York: fast, direct, says things like 'listen' and 'c'mon'",
    "plain and practical",
    "chatty, adds one tiny personal detail",
    "very brief, few words",
    "polite but firm",
]

# Kokoro voices (American + British English). Speed adjusts with mood/age.
VOICES = {
    ("female", "us"): ["af_heart", "af_bella", "af_nicole", "af_sarah", "af_nova", "af_river", "af_jessica", "af_kore", "af_aoede", "af_sky"],
    ("male", "us"): ["am_michael", "am_adam", "am_eric", "am_liam", "am_onyx", "am_echo", "am_puck", "am_fenrir"],
    ("female", "gb"): ["bf_emma", "bf_isabella", "bf_alice", "bf_lily"],
    ("male", "gb"): ["bm_george", "bm_lewis", "bm_daniel", "bm_fable"],
}
SPEED = {"panicked": 1.15, "rushed": 1.12, "angry": 1.05, "in_shock": 0.92, "confused": 0.95, "calm": 1.0, "frustrated": 1.05}


def make(scenario: dict, difficulty: str = "normal", rng: random.Random | None = None) -> dict:
    r = rng or random.Random()
    gender = r.choice(["female", "male"])
    first, last = r.choice(FIRST[gender]), r.choice(LAST)
    visitor = scenario["id"] in ("jfk_airport", "yankee_stadium") and r.random() < 0.7
    age = r.choice([19, 24, 31, 38, 45, 52, 60, 67, 74]) if scenario["id"] != "senior_reduced_fare" else 66
    if scenario["id"] in ("lost_backpack",):
        age = r.choice([22, 29, 35])
    if scenario.get("emergency"):
        mood = r.choice(EMERGENCY_MOODS)
    else:
        pool = NORMAL_MOODS if difficulty != "easy" else ["calm", "confused", "rushed"]
        if difficulty == "hard":
            pool = ["frustrated", "angry", "rushed", "frustrated"]
        mood = r.choice(pool)
    if scenario["id"] == "unhoused_shelter":
        mood = r.choice(["calm", "frustrated", "confused"])
    origin = r.choice(VISITOR_FROM) if visitor else None
    accent = "gb" if origin in ("London", "Manchester", "Sydney") else "us"
    if scenario["id"] == "jfk_airport":
        accent, origin = "gb", origin if origin in ("London", "Manchester") else "London"
    lep = scenario.get("lep")
    voice = r.choice(VOICES[(gender, accent)])
    speed = SPEED.get(mood, 1.0) * (0.92 if age >= 65 else 1.0)
    background = (f"a visitor from {origin}" if origin else
                  f"a {r.choice(JOBS) if age < 66 else 'retiree'} who lives in {r.choice(HOODS)}")
    return {
        "name": f"{first} {last}", "first": first, "gender": gender, "age": age, "background": background,
        "mood": mood, "mood_text": MOODS[mood], "style": r.choice(STYLES) if not lep else "limited English: short broken sentences, some Spanish words",
        "language": lep or "English", "voice": voice, "speed": round(speed, 2),
        "initials": first[0] + last[0],
    }


def public(p: dict) -> dict:
    """What the agent can 'see' — no hidden scenario details."""
    return {k: p[k] for k in ("name", "initials", "gender", "age", "mood", "language", "voice")}
