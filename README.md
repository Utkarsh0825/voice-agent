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

## Live call with Haru‑4B (Open chat → "Live call · Haru")
[Haru‑4B](https://huggingface.co/higurashi-ai/Haru-4B) is a full‑duplex speech‑to‑speech model: it listens and
talks at the same time in 133 ms frames, so you can interrupt each other like a real phone call. This app uses the
8‑bit MLX build `nano16/Haru-4B-mlx-8bit` (6.6 GB, Apache‑2.0).
- **Measured on this M4 Air:** 80 ms per 133 ms frame (0.60× real time), 0 dropped frames, peak 6.8 GB memory,
  ~3 s load and ~2 s connect.
- Personas: **NYC companion** (chat about anything), **Live subway customer** (a random scenario customer opens the
  conversation; practice only, not scored), **Haru original**.
- Voice: any of the 26 Kokoro voices; a short reference clip is generated and Haru speaks in that voice.
- Use **headphones**; otherwise Haru can hear itself through the speakers.
- While a Haru call is active the chat models are unloaded to keep memory safe. They reload automatically when you
  go back to Training or Turn‑based chat.
- Haru is a research base model. It doesn't follow instructions strictly and can drift or state wrong facts, so
  scored training always uses the guarded Training mode.

## Natural pronunciation
Before speaking, the customer's text is converted to how a New Yorker would say it (the screen text is unchanged):
911 → "nine one one" (also 988 / 311 / 511), phone numbers read digit by digit, OMNY / NYPD / MTA / EMS / JFK
spelled out, "42 St" → "42nd Street", "Av" → "Avenue", "A/C" → "A and C", "$3.00" → "3 dollars", web
addresses → "lost and found dot M T A dot info", plus local names (Houston = "HOW‑stun", Throop = "troop",
DeKalb, Kosciuszko, Schermerhorn, Mosholu…). Unknown words fall back to eSpeak. Add your own words in
`config/pronunciations.json` (for example `"OMNY": "omni"`, the MTA's official pronunciation) and restart.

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
FlashLabs Chroma‑4B is CUDA‑only and does not run on a Mac.
