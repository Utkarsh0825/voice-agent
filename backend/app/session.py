"""Conversation sessions (training role-play and open chat) and scoring."""
from __future__ import annotations

import json
import random
import re
import time
import uuid

from . import live, personas, prompts
from .llm import ENGINE, ROOT
from .scenarios import SCENARIOS, get

SESS_DIR = ROOT / "data" / "sessions"
SESS_DIR.mkdir(parents=True, exist_ok=True)
SESSIONS: dict[str, dict] = {}
MAX_Q = 5

SETTINGS = {"guardrails": True, "chat_model": "Qwen3-4B-Instruct-2507-4bit", "judge_model": "Qwen3-4B-Instruct-2507-4bit",
            "difficulty": "normal", "voice": True, "hands_free": True, "show_station_panel": True, "show_reference": False,
            "open_voice": "af_heart", "open_name": "Ava"}
SETTINGS_FILE = ROOT / "data" / "settings.json"
if SETTINGS_FILE.exists():
    SETTINGS.update(json.loads(SETTINGS_FILE.read_text()))


def save_settings(patch: dict) -> dict:
    SETTINGS.update({k: v for k, v in patch.items() if k in SETTINGS})
    SETTINGS_FILE.write_text(json.dumps(SETTINGS, indent=2))
    return SETTINGS


# ---------------------------------------------------------------- text cleanup
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def clean(text: str) -> tuple[str, bool]:
    ended = "[END]" in text.upper() or "[DONE]" in text.upper()
    t = re.sub(r"\[/?(END|DONE)\]", "", text, flags=re.I)
    t = re.sub(r"\(director:.*?\)", "", t, flags=re.I | re.S)
    t = re.sub(r"^\s*(customer|you|me|\w+ \w+)\s*:\s*", "", t.strip(), flags=re.I) if re.match(r"^\s*\w+( \w+)?\s*:", t) else t
    t = EMOJI.sub("", t).replace("*", "").replace("#", "").strip().strip('"').strip()
    t = re.sub(r"\s*\n+\s*", " ", t)
    words = t.split()
    if len(words) > 45:  # hard cap on turn length, cut at a sentence end
        cut = " ".join(words[:45])
        m = re.search(r"^(.*[.?!])", cut)
        t = m.group(1) if m else cut
    return t.strip(), ended


def similar(a: str, b: str) -> float:
    wa, wb = set(re.findall(r"\w+", a.lower())), set(re.findall(r"\w+", b.lower()))
    return len(wa & wb) / max(1, len(wa | wb))


# ---------------------------------------------------------------- training sessions
def start(scenario_id: str | None) -> dict:
    sc = get(scenario_id) if scenario_id else random.choice(SCENARIOS)
    if not sc:
        raise KeyError(scenario_id)
    persona = personas.make(sc, SETTINGS["difficulty"])
    facts = live.bind(sc)
    sid = "s_" + uuid.uuid4().hex[:10]
    sess = {"id": sid, "mode": "training", "scenario": sc, "persona": persona, "facts": facts, "started": time.time(),
            "system": prompts.customer_system(persona, sc, facts, SETTINGS["difficulty"]),
            "history": [], "turns": [], "ended": False, "end_reason": None, "q_count": 0, "score": None}
    SESSIONS[sid] = sess
    msg = _customer_turn(sess, prompts.opener_instruction(sc, facts))
    return sess, msg


def _customer_turn(sess: dict, user_content: str) -> dict:
    sess["history"].append({"role": "user", "content": user_content})
    msgs = [{"role": "system", "content": sess["system"]}] + sess["history"]
    previous = [t["text"] for t in sess["turns"] if t["role"] == "customer"]
    out, text, ended = None, "", False
    for attempt in range(2):
        out = ENGINE.generate(SETTINGS["chat_model"], msgs, max_tokens=110, temp=0.85 if attempt == 0 else 1.0,
                              cache_key=sess["id"] if attempt == 0 else None)
        text, ended = clean(out["text"])
        closing = bool(re.search(r"\b(thank|thanks|appreciate|unsatisfied|got it, bye|alright, bye)\b", text, re.I))
        ended = ended and closing and "?" not in text and len(sess["turns"]) > 0
        if not ended and len(sess["turns"]) > 0 and closing and "unsatisfied" in text.lower():
            ended = True
        if text and not any(similar(text, p) > 0.7 for p in previous):
            break
        msgs = msgs[:-1] + [{"role": "user", "content": user_content + " (Director: do not repeat yourself; say something new or close.)"}]
    if not text:
        text, ended = "Okay. Thank you.", True
    sess["history"].append({"role": "assistant", "content": out["text"]})
    is_question = not ended
    if is_question:
        sess["q_count"] += 1
    turn = {"role": "customer", "text": text, "ended": ended, "stats": out["stats"], "t": time.time()}
    sess["turns"].append(turn)
    if ended:
        sess["ended"], sess["end_reason"] = True, "unsatisfied" if "unsatisfied" in text.lower() else "resolved"
    return turn


def agent_reply(sid: str, text: str) -> dict:
    sess = SESSIONS[sid]
    if sess["ended"]:
        raise ValueError("Conversation already ended")
    sess["turns"].append({"role": "agent", "text": text.strip(), "t": time.time()})
    note = prompts.turn_note(sess["q_count"], MAX_Q)
    content = text.strip() + (f"\n\n{note}" if note else "")
    final = sess["q_count"] >= MAX_Q
    turn = _customer_turn(sess, content)
    if not turn["ended"] and (final or sess["q_count"] > MAX_Q):     # hard cap: 5 questions, then close
        turn["ended"] = True
        sess["ended"] = True
        sess["end_reason"] = "unsatisfied" if "unsatisfied" in turn["text"].lower() else "cap"
    return turn


def end(sid: str) -> dict:
    sess = SESSIONS[sid]
    sess["ended"] = True
    sess["end_reason"] = sess["end_reason"] or "agent_ended"
    ENGINE.drop_cache(sid)
    return sess


# ---------------------------------------------------------------- scoring
WEIGHT = {"met": 1.0, "partial": 0.5, "missed": 0.0}


def _json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON")
    raw = m.group(0)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        raw = re.sub(r",\s*([}\]])", r"\1", raw)
        return json.loads(raw)


def score(sid: str) -> dict:
    sess = SESSIONS[sid]
    if sess.get("score"):
        return sess["score"]
    sc, facts = sess["scenario"], sess["facts"]
    agent_lines = [t["text"] for t in sess["turns"] if t["role"] == "agent"]
    transcript = "\n".join(f"{'AGENT' if t['role'] == 'agent' else 'CUSTOMER'}: {t['text']}" for t in sess["turns"])
    checklist = sc["checklist"]
    result: dict = {}
    if agent_lines:
        for attempt in range(2):
            out = ENGINE.generate(SETTINGS["judge_model"], [{"role": "user", "content": prompts.judge_prompt(
                sc, facts, transcript, checklist, agent_lines)}], max_tokens=700, temp=0.0 if attempt == 0 else 0.3)
            try:
                result = _json(out["text"])
                break
            except Exception:
                result = {}
    agent_text = " ".join(agent_lines).lower()
    judged = result.get("items", {}) if isinstance(result.get("items"), dict) else {}
    items, got, total, critical_fail = [], 0.0, 0.0, []
    for c in checklist:
        j = judged.get(c["id"], {}) if isinstance(judged.get(c["id"]), dict) else {}
        st = j.get("status") if j.get("status") in WEIGHT else "missed"
        lines = [n for n in (j.get("lines") or []) if isinstance(n, int) and 1 <= n <= len(agent_lines)]
        kw_hit = bool(c["keywords"]) and any(k in agent_text for k in c["keywords"])
        if st == "missed" and (lines or kw_hit):
            st = "partial"            # judge cited a line / key words were said: don't call it fully missed
        if c["keywords"] and not kw_hit and st != "missed":
            st = "partial" if lines else "missed"   # key words never said by the agent: at most partial
        if not agent_lines:
            st = "missed"
        got += WEIGHT[st] * c["weight"]
        total += c["weight"]
        if c["critical"] and st == "missed":
            critical_fail.append(c["text"])
        ev = " / ".join(agent_lines[n - 1] for n in lines[:2]) if lines else ("" if st == "missed" else "(paraphrased)")
        items.append({"id": c["id"], "text": c["text"], "status": st, "critical": c["critical"], "evidence": ev})
    subs = {k: max(1, min(5, int(result.get(k, 1) or 1))) for k in ("understanding", "accuracy", "empathy", "clarity", "resolution")}
    if not agent_lines:
        subs = {k: 1 for k in subs}
    coverage = got / total if total else 0
    quality = sum(subs.values()) / 25
    pct = round(100 * (0.65 * coverage + 0.35 * quality))
    if critical_fail:
        pct = min(pct, 30)
    if coverage < 0.35 and subs["resolution"] <= 2:
        pct = min(pct, 30)          # the customer got essentially no help
    any_missed = any(i["status"] == "missed" for i in items)
    stars = 1 if pct < 40 else 2 if pct < 60 else 3 if pct < 75 else 4 if (pct < 90 or any_missed) else 5
    label = {1: "Poor", 2: "Fair", 3: "Average", 4: "Good", 5: "Excellent"}[stars]
    fell = [s for s in result.get("fell_short", []) if isinstance(s, str)][:3]
    if all(i["status"] == "met" for i in items):
        fell = fell[:1]
    if critical_fail:
        fell = [f"Safety-critical step missed: {critical_fail[0]}"] + fell[:2]
    out = {"score": stars, "label": label, "percent": pct, "coverage": round(coverage * 100), "subscores": subs,
           "checklist": items, "critical_fail": bool(critical_fail),
           "fell_short": fell or (["No response from the agent."] if not agent_lines else []),
           "improve": [s for s in result.get("improve", []) if isinstance(s, str)][:3],
           "ideal_line": result.get("ideal_line", ""), "summary": result.get("summary", "") or
           ("The agent did not respond." if not agent_lines else ""),
           "outcome": sess["end_reason"], "questions": sess["q_count"], "judge_model": SETTINGS["judge_model"],
           "links": sc["link_items"], "facts": {k: v for k, v in facts.items() if k not in ("live_used",)},
           "line": f"Conversation Review Score: {stars} — {result.get('summary', label)}"}
    sess["score"] = out
    _persist(sess)
    return out


def _persist(sess: dict) -> None:
    rec = {"id": sess["id"], "scenario": sess["scenario"]["id"], "title": sess["scenario"]["title"],
           "persona": personas.public(sess["persona"]) | {"background": sess["persona"]["background"]},
           "facts": sess["facts"], "turns": sess["turns"], "score": sess["score"], "started": sess["started"],
           "ended": time.time()}
    (SESS_DIR / f"{sess['id']}.json").write_text(json.dumps(rec, indent=2, default=str))


def history(limit: int = 50) -> list[dict]:
    rows = []
    for p in sorted(SESS_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
        d = json.loads(p.read_text())
        rows.append({"id": d["id"], "title": d["title"], "persona": d["persona"]["name"], "score": d["score"]["score"],
                     "percent": d["score"]["percent"], "label": d["score"]["label"], "ended": d["ended"]})
    return rows


# ---------------------------------------------------------------- open chat (guardrails off)
def open_start() -> dict:
    sid = "o_" + uuid.uuid4().hex[:10]
    sess = {"id": sid, "mode": "open", "history": [], "turns": [], "system": prompts.open_system(SETTINGS["open_name"])}
    SESSIONS[sid] = sess
    return sess


def open_reply(sid: str, text: str) -> dict:
    sess = SESSIONS[sid]
    sess["history"].append({"role": "user", "content": text})
    sess["history"] = sess["history"][-20:]
    out = ENGINE.generate(SETTINGS["chat_model"], [{"role": "system", "content": sess["system"]}] + sess["history"],
                          max_tokens=220, temp=0.8, cache_key=sid)
    reply = EMOJI.sub("", out["text"]).replace("*", "").strip()
    sess["history"].append({"role": "assistant", "content": out["text"]})
    return {"role": "assistant", "text": reply, "stats": out["stats"]}
