"""Prompts: the customer role, the per-turn step tracker and the coaching review."""
from __future__ import annotations

import re

POLICY_FACTS = """Reference facts (NYCT, 2026): subway/local bus fare $3.00; reduced fare $1.50 (65+, disability, Medicare);
OMNY weekly cap $35; OMNY help 877-789-6669 / omny.info; lost items: lostandfound.mta.info or 511; never go onto the
tracks - crews retrieve items when safe; emergencies 911; mental-health crisis 988; red Help Point = emergency, green =
information; service animals allowed, pets in carriers; smoking prohibited; shelter and outreach via 311."""

TOUGH = {"easy": "Be cooperative.", "normal": "Be realistic.",
         "hard": "Be a tough NYC customer: blunt, impatient, challenge vague answers."}


def customer_system(persona: dict, scenario: dict, facts: dict, situation: str, goal: str, difficulty: str) -> str:
    live = ""
    if facts.get("live_used"):
        for k in ("alert", "arrivals", "serving"):
            if facts.get(k):
                live += f"\nReal MTA info right now ({k}): {facts[k]}"
    lep = ""
    if persona["language"] != "English":
        lep = (f"\nYou speak {persona['language']} and very little English. Use short broken English with a few "
               f"{persona['language']} words. Say you don't understand if the agent uses jargon.")
    return f"""You are role-playing a real New York City Subway CUSTOMER talking out loud to a Station Agent at the booth at {facts.get('station', 'the station')}. This is a voice training simulation.

WHO YOU ARE: {persona['name']}, {persona['age']}, {persona['gender']}, {persona['background']}. Mood: {persona['mood_text']}. Style: {persona['style']}.{lep}
YOUR SITUATION: {situation}
WHAT YOU WANT: {goal}{live}

RULES:
- You are ONLY the customer. Never act as staff, never explain procedures, never tell the agent how to do the job.
- One short spoken turn, max 30 words, plain words, contractions. No lists, emojis, stage directions, labels or quotation marks.
- ANSWER the agent's question first, directly, with a concrete detail. Invent small believable details if needed and stay consistent.
- Never repeat or rephrase something you already said.
- React to what the agent actually says: accept good advice, push on vague answers, push back on wrong or unsafe ones.
- Stay on your transit problem. If the agent talks about anything else, steer back.
- {TOUGH[difficulty]}
Output ONLY your spoken words."""


def director(open_need: str | None) -> str:
    if not open_need:
        return ""
    return (f"(Director, private: you still don't feel sorted about this: \"{open_need}\". Answer the agent first. If it "
            "fits naturally, add ONE short worry or question a rider would have about it. Do not quote these words.)")


def closing(resolved: bool) -> str:
    if resolved:
        return ("(Director: your problem is handled. Say a short genuine goodbye thanking the agent, mentioning what you "
                "will do now. No questions.)")
    return ("(Director: you are leaving now without the help you needed. Say one short closing line starting with "
            "\"I'm unsatisfied because\" and give the reason. No questions.)")


def tracker(customer_line: str, agent_line: str, action: str) -> str:
    action = re.sub(r"\s*\([^)]*\)", "", action)   # bracketed examples made the check too strict
    return f"""You check a trainee subway Station Agent, strictly. Judge ONLY the words in the reply.
CUSTOMER said: "{customer_line}"
AGENT replied: "{agent_line}"

Does the AGENT'S reply itself actually do this: "{action}"?
Only the MAIN point matters: extra details in brackets are optional, and where the action offers alternatives ("/" or "or")
any one of them is enough. Different words with the same meaning count.
Answer NO if the reply is about something else or only hints at it. Answer YES or NO."""


def review(title: str, situation: str, numbered: str, steps: str) -> str:
    return f"""You coach MTA Station Agents. Be specific, kind and practical. No scores.

SCENARIO: {title}
WHAT REALLY HAPPENED: {situation}
{POLICY_FACTS}

CONVERSATION (A = agent, numbered):
{numbered}

CORRECT STEPS (DONE or MISSED):
{steps}

Write plain text lines in exactly these formats, nothing else:
SUMMARY: one sentence on how it went and the main thing to improve.
FIX <agent line number> | what was weak about it | the exact words to say instead
SAY <step number> | the exact words the agent should have said for this MISSED step
ASK: a question the agent should have asked to get clarity
Give up to 4 FIX lines (only for lines that could really be better), one SAY line for each MISSED step, up to 3 ASK lines.
Speak the suggested words as the agent would, first person. Use ONLY facts written above: never invent bus routes,
train lines, times, wait estimates, platform numbers, prices, free items or policies. If a detail is unknown, the agent should say they will check."""
