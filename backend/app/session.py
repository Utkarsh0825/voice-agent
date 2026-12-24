"""One live role-play held in memory only: step tracking, when to end, and the coaching review.
Nothing about a conversation is written to disk; it is gone when the app closes."""
from __future__ import annotations

import json
import random
import re
import time
import uuid

from . import live, personas, prompts, scenarios
from .llm import ENGINE, MODAL_APP, STATE_DIR

SETTINGS = {"model": "Qwen3-4B-Instruct-2507-4bit", "difficulty": "normal", "length": "normal", "talk_mode": "auto",
            "pause_ms": 900, "booth_monitor": True, "voice_speed": 1.0, "show_steps": False,
            "show_station_panel": True, "show_reference": False}
SETTINGS_FILE = STATE_DIR / "settings.json"
SETTINGS_FILE.parent.mkdir(exist_ok=True)
if SETTINGS_FILE.exists():
    SETTINGS.update({k: v for k, v in json.loads(SETTINGS_FILE.read_text()).items() if k in SETTINGS})


def save_settings(patch: dict) -> dict:
    SETTINGS.update({k: v for k, v in patch.items() if k in SETTINGS})
    SETTINGS_FILE.write_text(json.dumps(SETTINGS, indent=2))
    return SETTINGS


# Guard rails on conversation length: (max agent turns, max minutes, turns allowed with no progress)
LENGTHS = {"short": (8, 4, 3), "normal": (12, 6, 4), "long": (18, 9, 5)}
RESOLVED_AT = 0.7
SESSIONS: dict[str, dict] = {}
MAX_SESSIONS = 3

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
GOODBYE = re.compile(r"\b(have a (good|great|nice|safe) (one|day|night|evening|trip)|good ?bye|take care)\b", re.I)
STRONG = {"911", "ems", "ambulance", "paramedic", "police", "nypd", "fdny"}


def clean(text: str) -> str:
    t = re.sub(r"\[[^\]]*\]|\(director[^)]*\)", "", text, flags=re.I)
    t = re.sub(r"^\s*(customer|you|me)\s*:\s*", "", t.strip(), flags=re.I)
    t = EMOJI.sub("", t).replace("*", "").replace("#", "").strip().strip('"').strip()
    t = re.sub(r"\s*\n+\s*", " ", t)
    words = t.split()
    if len(words) > 40:
        cut = " ".join(words[:40])
        m = re.search(r"^(.*[.?!])", cut)
        t = m.group(1) if m else cut
    return t


def similar(a: str, b: str) -> float:
    wa, wb = set(re.findall(r"\w+", a.lower())), set(re.findall(r"\w+", b.lower()))
    return len(wa & wb) / max(1, len(wa | wb))


def has_word(words: list[str], text: str) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text, re.I) for w in words)


GREETING = {"panicked": "Please, help! ", "in_shock": "Um... excuse me. ", "rushed": "Hey, quick. ",
            "angry": "Hey! ", "frustrated": "Listen. ", "confused": "Sorry, excuse me. ", "calm": "Hi. "}


def start(scenario_id: str | None) -> tuple[dict, dict]:
    sc = scenarios.get(scenario_id) if scenario_id else random.choice(scenarios.everything())
    if not sc:
        raise KeyError(scenario_id)
    persona = personas.make(sc, SETTINGS["difficulty"])
    facts = live.bind(sc)
    situation, goal = scenarios.fill(sc["situation"], facts), sc["goal"]
    opener = GREETING.get(persona["mood"], "") + scenarios.fill(sc["opener"], facts)
    sid = "s_" + uuid.uuid4().hex[:10]
    sess = {"id": sid, "scenario": sc, "persona": persona, "facts": facts, "situation": situation,
            "system": prompts.customer_system(persona, sc, facts, situation, goal, SETTINGS["difficulty"]),
            "history": [{"role": "user", "content": "(You walk up to the booth.)"}, {"role": "assistant", "content": opener}],
            "turns": [{"role": "customer", "text": opener}], "done": set(), "stall": 0, "agent_turns": 0,
            "started": time.time(), "ended": False, "end_reason": None, "review": None}
    for old in list(SESSIONS)[: max(0, len(SESSIONS) - MAX_SESSIONS + 1)]:
        ENGINE.drop_cache(old)
        ENGINE.drop_cache(f"{old}-track")
        SESSIONS.pop(old, None)
    SESSIONS[sid] = sess
    return sess, {"role": "customer", "text": opener, "ended": False}


# ---------------------------------------------------------------- which correct steps has the agent done?
def track(sess: dict, agent_text: str) -> list[str]:
    pending = [c for c in sess["scenario"]["checklist"] if c["id"] not in sess["done"]]
    if not pending or len(agent_text.split()) < 3:
        return []
    last = sess["turns"][-1]["text"]
    new = []
    checks = []
    for c in pending:
        keywords = c.get("keywords") or []
        if has_word([k for k in keywords if k in STRONG], agent_text):
            new.append(c["id"])
            continue
        if keywords and not has_word(keywords, agent_text):
            continue
        checks.append((c["id"], prompts.tracker(last, agent_text, c["text"])))
    if checks:
        mid = SETTINGS["model"]
        if MODAL_APP:
            answers = ENGINE.check_steps(mid, [prompt for _, prompt in checks])
        else:
            answers = [
                ENGINE.generate(mid, [{"role": "user", "content": prompt}], max_tokens=3, temp=0.0,
                                cache_key=f"{sess['id']}-track")["text"]
                for _, prompt in checks
            ]
        new.extend(cid for (cid, _), answer in zip(checks, answers) if answer.strip().upper().startswith("YES"))
    sess["done"].update(new)
    return new


def progress(sess: dict) -> tuple[float, bool]:
    items = sess["scenario"]["checklist"]
    total = sum(c["weight"] for c in items) or 1
    got = sum(c["weight"] for c in items if c["id"] in sess["done"])
    critical_left = any(c["critical"] and c["id"] not in sess["done"] for c in items)
    return got / total, critical_left


def decide_end(sess: dict, agent_text: str) -> str | None:
    """The app, not the model, decides when a conversation is over."""
    max_turns, max_minutes, max_stall = LENGTHS.get(SETTINGS["length"], LENGTHS["normal"])
    share, critical_left = progress(sess)
    n = sess["agent_turns"]
    good = share >= RESOLVED_AT and not critical_left
    if (good and n >= 2) or share >= 0.999:
        return "resolved"
    if GOODBYE.search(agent_text) and n >= 2:
        return "resolved" if good else "agent_closed"
    if n >= max_turns or time.time() - sess["started"] > max_minutes * 60:
        return "resolved" if good else "time_limit"
    if sess["stall"] >= max_stall:
        return "no_progress"
    return None


def steps(sess: dict) -> list[dict]:
    return [{"id": c["id"], "text": c["text"], "critical": c["critical"], "done": c["id"] in sess["done"]}
            for c in sess["scenario"]["checklist"]]


def agent_reply(sid: str, text: str) -> dict:
    sess = SESSIONS[sid]
    if sess["ended"]:
        raise ValueError("Conversation already ended")
    text = text.strip()[:600]
    new = track(sess, text)
    sess["turns"].append({"role": "agent", "text": text})
    sess["agent_turns"] += 1
    sess["stall"] = 0 if new else sess["stall"] + 1
    reason = decide_end(sess, text)
    if reason:
        note = prompts.closing(reason == "resolved")
    else:
        need = next((c["text"] for c in sorted(sess["scenario"]["checklist"], key=lambda c: -c["weight"])
                     if c["id"] not in sess["done"]), None)
        note = prompts.director(need if sess["agent_turns"] >= 2 else None)
    content = f"{text}\n\n{note}" if note else text
    msgs = [{"role": "system", "content": sess["system"]}] + sess["history"] + [{"role": "user", "content": content}]
    previous = [t["text"] for t in sess["turns"] if t["role"] == "customer"]
    reply = ""
    for attempt in range(2):
        out = ENGINE.generate(SETTINGS["model"], msgs, max_tokens=80, temp=0.8 + 0.2 * attempt,
                              cache_key=sid if attempt == 0 else None)
        reply = clean(out["text"])
        if reply and not any(similar(reply, p) > 0.7 for p in previous):
            break
    if reason and (not reply or "?" in reply):
        reply = "Okay, thank you for your help." if reason == "resolved" else "I'm unsatisfied because I still don't know what happens next."
    reply = reply or "Sorry, can you say that again?"
    sess["history"] += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
    sess["turns"].append({"role": "customer", "text": reply})
    if reason:
        sess["ended"], sess["end_reason"] = True, reason
    return {"role": "customer", "text": reply, "ended": bool(reason), "end_reason": reason, "new_steps": new}


# ---------------------------------------------------------------- coaching review
TIMING = re.compile(r"\d+\s*(?:(?:to|-|–)\s*\d+\s*)?(?:minutes?|mins?|hours?)\b", re.IGNORECASE)


def no_guesses(text: str, facts: str) -> str:
    """Drop sentences that quote a wait time the model made up."""
    parts = re.split(r"(?<=[.?!])\s+", text)
    return " ".join(x for x in parts if not (m := TIMING.search(x)) or m.group(0).lower() in facts.lower())


def parse_review(raw: str, n_lines: list[str], ids: list[str]) -> dict:
    out = {"summary": "", "fixes": [], "say": {}, "ask": []}
    for line in raw.splitlines():
        line = line.strip().lstrip("-• ").replace("**", "")
        if line.upper().startswith("SUMMARY:"):
            out["summary"] = line[8:].strip()
        elif line.upper().startswith("ASK:"):
            out["ask"].append(line[4:].strip().strip('"'))
        elif m := re.match(r"FIX\s*<?A?(\d+)>?\s*\|([^|]+)\|(.+)", line, re.I):
            i = int(m.group(1))
            if 1 <= i <= len(n_lines):
                out["fixes"].append({"said": n_lines[i - 1], "why": m.group(2).strip().strip('"'), "better": m.group(3).strip().strip('"')})
        elif (m := re.match(r"SAY\s*<?(?:step)?\s*(\d+)>?\s*[|:](.+)", line, re.I)) and 1 <= int(m.group(1)) <= len(ids):
            out["say"][ids[int(m.group(1)) - 1]] = m.group(2).split("|")[-1].strip().strip('"')
    return out


def review(sid: str) -> dict:
    sess = SESSIONS[sid]
    sess["ended"] = True
    sess["end_reason"] = sess["end_reason"] or "agent_ended"
    ENGINE.drop_cache(sid)
    if sess["review"]:
        return sess["review"]
    sc = sess["scenario"]
    lines = [t["text"] for t in sess["turns"] if t["role"] == "agent"]
    n = 0
    conv = []
    for t in sess["turns"]:
        if t["role"] == "agent":
            n += 1
            conv.append(f"A{n}: {t['text']}")
        else:
            conv.append(f"CUSTOMER: {t['text']}")
    all_steps = steps(sess)
    state = "\n".join(f"{i} [{'DONE' if s['done'] else 'MISSED'}]: {s['text']}" for i, s in enumerate(all_steps, 1))
    known = "; ".join(f"{k}: {sess['facts'][k]}" for k in ("station", "line", "alert", "arrivals", "equipment", "eta") if sess["facts"].get(k))
    parsed = {"summary": "", "fixes": [], "say": {}, "ask": []}
    if lines:
        raw = ENGINE.generate(SETTINGS["model"], [{"role": "user", "content": prompts.review(
            sc["title"], f"{sess['situation']} Known facts: {known}", "\n".join(conv), state)}], max_tokens=700, temp=0.2)["text"]
        parsed = parse_review(raw, lines, [c["id"] for c in sc["checklist"]])
    heard = f"{sess['situation']} {known} " + " ".join(lines)
    items = [s | {"say": "" if s["done"] else no_guesses(parsed["say"].get(s["id"], ""), heard)} for s in all_steps]
    parsed["fixes"] = [f | {"better": no_guesses(f["better"], heard)} for f in parsed["fixes"]]
    parsed["fixes"] = [f for f in parsed["fixes"] if f["better"]]
    sess["review"] = {
        "title": sc["title"], "outcome": sess["end_reason"], "situation": sess["situation"], "steps": items,
        "summary": parsed["summary"] or ("You ended before replying. Here is the correct approach." if not lines else ""),
        "fixes": parsed["fixes"][:4], "ask": parsed["ask"][:3], "transcript": sess["turns"],
        "links": sc.get("link_items", [])}
    return sess["review"]
