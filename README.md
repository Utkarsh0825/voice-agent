# Station Agent Trainer

A voice role‑play trainer for NYC Subway Station Agents. You are the Station Agent at the booth. The AI plays a
New York customer with one of 30 real‑world problems. When the conversation ends, it scores you 1–5 with
specific feedback on where you fell short and how to help better.

```bash
scripts/start.sh --open      # → http://127.0.0.1:8100
scripts/stop.sh
```

## How a session works
1. Pick a card, or **Random customer**. A New Yorker walks up with a randomized name, age, background, mood and
   speaking style, and one of 26 natural voices (male/female, American/British).
2. The customer speaks. With **hands‑free** on, the mic opens automatically after they finish. Talk normally; a
   ~1‑second pause ends your turn. You can also click the mic (push‑to‑talk) or type.
3. The customer stays strictly in role as an NYCT customer. They ask at most 5 questions, never repeat
   themselves, push back on vague answers, and end with "Thank you" or "I'm unsatisfied because…".
4. A **review popup** follows: a 1–5 score with %, five sub‑scores (understanding, accuracy, empathy, clarity,
   resolution), where you fell short, what to do next time, a "Try saying…" line, the checklist with evidence
   from your own words, and official MTA links. Missing a safety‑critical step (for example not calling 911 for a
   medical emergency) caps the score at 1 (Poor).
5. Your past sessions and average score are under **History** (clock icon).

## Live MTA data (real time, no API key)
- **Service alerts** feed. "Weekend Service Change", "Sick Passenger Delay", "Late Note" and "Game Day Route" are
  built on a real alert running right now.
- **Elevator outages** feed. "Elevator Alternative" uses an elevator that is actually out right now.
- **GTFS‑realtime arrivals**. The right‑hand station panel shows a live countdown clock, alerts and elevator
  status for the customer's station. The scorer judges your answer against the same data.

## Modes & settings (gear icon)
| Setting | What it does |
|---|---|
| **Training ↔ Open chat** (top switch) | Training = NYCT guardrails, customer role only, scored. Open chat = guardrails off: free voice conversation on any topic. |
| Customer difficulty | Easy / Realistic / Tough NYC (blunt, impatient, challenges vague answers) |
| Conversation model / Scoring model | Qwen3 4B Instruct (default, best balance) or Llama 3.2 3B (fastest) |
| Voice, Hands‑free | Neural voices on/off; automatic mic after each customer turn |
| Station panel, Quick reference | Live station info; fare/phone cheat‑sheet (training aid) |
| Open‑chat name & voice | Companion persona for open chat, with voice preview |

## Scenarios (30)
Your 10: Phone on Track, Child Missed Train, Bleeding Injury, Fire in Trash Cans, Smoking Suitcase, Train Timing,
Knife Threat, Wheelchair Access Gate, Elevator Alternative, Payment Failure.

20 new ones: Game Day Route (Yankee Stadium), Double Charged (OMNY), Senior Half Fare, Bag Left on Train, Being
Followed (harassment), Man Collapsed, Weekend Service Change (live), Limited English (Spanish speaker, "I Speak"
card), Low Vision Rider, Service Dog, Fare Evaders, Sick Passenger Delay (live), Person at Platform Edge (crisis,
988), Needs Shelter (311 / outreach), Tapped but Gate Didn't Open, Smoking on Platform, Airport with Luggage
(AirTrain), Flooded Stairs, Person on Tracks, Late Note for Boss (delay verification).

Each scenario has hidden facts for the customer and a weighted checklist of what a strong agent does. Edit or add
scenarios in `backend/app/scenarios.py`.

### Reference sources behind the checklists
MTA service alerts · Customer Service Centers · Reduced‑Fare program · OMNY help · MTA Lost and Found · Accessibility
and elevator status · Access‑A‑Ride · Rules of conduct · Delay verification · NY State Office of Language Access ·
Fair Fares NYC · NYC 311 · 988 Lifeline. Facts checked Nov 2026: fare $3.00, reduced $1.50, weekly cap $35 (12
rides), OMNY 877‑789‑6669, lost items at lostandfound.mta.info or 511, never retrieve items from tracks. These
links appear in each score popup.

## What runs where
| Part | Engine | Measured on this Mac |
|---|---|---|
| Customer / chat brain | MLX `Qwen3-4B-Instruct-2507-4bit` (shared with SignalAi via symlink) | first word ≈0.26 s with prompt cache; ≈38 tok/s |
| Faster option | MLX `Llama-3.2-3B-Instruct-4bit` | ≈52 tok/s |
| Voices | Kokoro‑82M (mlx‑audio), 26 voices, speed varies with mood/age | ≈0.3–1.2 s per reply |
| Your speech → text | whisper.cpp `large-v3-turbo-q5_0` on 127.0.0.1:8179 | ≈1.6 s for a 5‑s sentence |
| Scoring | same MLX model, checklist with line citations + keyword grounding + safety caps | ≈10–15 s |

Everything except the live MTA feeds runs locally. If the internet is off, scenarios fall back to scripted details.

## Notes & limits
- The scorer is a 4B model. Scoring is grounded (it must cite your lines, safety rules are enforced in code), but
  its "Try saying" suggestions can occasionally contain an inaccurate detail. Use it as coaching, not certification.
- Diversity comes from names, neighborhoods, ages, jobs, moods, languages and voices, never from stereotypes.
- **Haru‑4B** (higurashi‑ai, full‑duplex speech‑to‑speech) was evaluated but not installed: it needs 6.6–10.5 GB
  of disk (only ~12 GB was free), and it's a base model that doesn't follow instructions, so it can't enforce the
  NYCT guardrails or the 5‑question/scoring flow. It would suit Open chat.
  FlashLabs Chroma‑4B is CUDA‑only and does not run on a Mac.
