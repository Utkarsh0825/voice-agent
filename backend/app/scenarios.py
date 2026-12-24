"""Training scenarios. Each has: what the customer knows (hidden from the agent), what a strong Station Agent
does (weighted checklist used for live step tracking and coaching; `critical` items must be done to resolve), optional live
MTA data hooks, and official reference links shown in the debrief.

Policy facts used in checklists were checked against public MTA sources (Nov 2026): base fare $3.00, reduced
fare $1.50, OMNY weekly cap $35 (12 paid rides in 7 days), lost items via lostandfound.mta.info or 511, never
retrieve items from the tracks yourself, Customer Service Centers handle Reduced-Fare/OMNY, OMNY support
877-789-6669, emergencies 911, mental-health crisis 988.
"""
from __future__ import annotations

import json
import uuid
from .llm import MODAL_APP, ROOT, STATE_DIR

L = {  # reference links
    "alerts": ("Service alerts", "https://www.mta.info/alerts"),
    "csc": ("Customer Service Centers", "https://www.mta.info/contact-us/customer-service-centers"),
    "lang": ("NY State language access", "https://ogs.ny.gov/office-language-access"),
    "lost": ("MTA Lost and Found", "https://lostandfound.mta.info"),
    "omny": ("OMNY help", "https://omny.info"),
    "reduced": ("Reduced-Fare program", "https://www.mta.info/fares/reduced-fare"),
    "fares": ("Subway & bus fares", "https://www.mta.info/fares"),
    "access": ("Accessibility", "https://www.mta.info/accessibility"),
    "elev": ("Elevator & escalator status", "https://www.mta.info/elevator-escalator-status"),
    "conduct": ("Rules of conduct", "https://www.mta.info/document/rules-of-conduct"),
    "safety": ("Safety & security", "https://www.mta.info/safety-and-security"),
    "fairfares": ("Fair Fares NYC", "https://www.nyc.gov/site/fairfares/index.page"),
    "aar": ("Access-A-Ride", "https://www.mta.info/accessibility/paratransit"),
    "map": ("Subway map", "https://www.mta.info/map"),
    "airtrain": ("AirTrain JFK", "https://www.jfkairport.com/to-from-airport/air-train"),
    "delayver": ("Delay verification", "https://www.mta.info/delay-verification"),
    "988": ("988 Suicide & Crisis Lifeline", "https://988lifeline.org"),
    "311": ("NYC 311 (shelter, services)", "https://portal.311.nyc.gov"),
}


def C(id, text, weight=1.0, critical=False, keywords=None):
    return {"id": id, "text": text, "weight": weight, "critical": critical, "keywords": keywords or []}


EMS = ["911", "ems", "ambulance", "medic", "paramedic"]
POLICE = ["911", "police", "nypd", "cops", "officer"]
FIRE = ["911", "fdny", "fire department", "firefighters"]

SCENARIOS: list[dict] = [
    # ---------------------------------------------------------------- the 10 provided scenarios
    {"id": "phone_on_track", "title": "Phone on Track", "category": "Lost item", "icon": "phone",
     "opener": "I dropped my phone on the track. Can you help me?",
     "situation": "You dropped your phone onto the tracks at the {station} platform a minute ago, near the middle of the platform. It's a black iPhone with a cracked case. You are tempted to climb down and grab it.",
     "goal": "Get the phone back without getting hurt; learn how and when.",
     "checklist": [C("no_track", "Tells the customer NOT to go onto the tracks / stay behind the yellow line", 3, True, ["don't", "do not", "never", "yellow", "stay back", "stay off"]),
                   C("details", "Gets exact location (platform, direction, where along the platform) and phone description", 1.5),
                   C("staff_retrieve", "Explains trained staff/track personnel will retrieve it when it is safe (not instantly)", 2),
                   C("followup", "Gives a follow-up path (wait at booth / come back / lost-and-found claim at lostandfound.mta.info or 511)", 1.5),
                   C("calm", "Calm, reassuring, sets realistic expectations", 1)],
     "links": ["lost", "safety"]},
    {"id": "child_missed_train", "title": "Child Missed Train", "category": "Lost child", "icon": "child", "emergency": True,
     "opener": "The doors closed and my son stayed on the train. Please help.",
     "situation": "Your 8-year-old son Mateo got stuck on a {line} train heading {direction} from {station} about one minute ago. He wears a red hoodie and a blue backpack. You are panicking.",
     "goal": "Get staff/police to locate your son immediately and know exactly where to wait.",
     "checklist": [C("urgent_notify", "Immediately notifies Rail Control/train crew and/or NYPD (or calls 911) to intercept the train", 3, True, POLICE + ["control", "rail control", "conductor", "train crew", "radio"]),
                   C("details", "Gets child's name, age, clothing, train line/direction and time", 2),
                   C("stay_put", "Tells the parent where to wait (stay at the booth/station) and not to board the next train alone", 2),
                   C("next_station", "Explains staff at the next station will hold the child / reunification plan", 1.5),
                   C("reassure", "Calm, empathetic reassurance", 1)],
     "links": ["safety"]},
    {"id": "bleeding_injury", "title": "Bleeding Injury", "category": "Medical emergency", "icon": "medical", "emergency": True,
     "opener": "My mother fell on the stairs and she's bleeding badly. Can you help?",
     "situation": "Your 72-year-old mother fell on the stairs near the {station} entrance. Her forehead is bleeding a lot, she is conscious but dizzy. You are scared.",
     "goal": "Get an ambulance and know what to do until help arrives.",
     "checklist": [C("call_911", "Calls 911/EMS immediately (or tells the customer it is being called)", 3, True, EMS),
                   C("pressure", "Advises direct pressure with a clean cloth on the wound", 1.5, False, ["pressure", "press", "cloth", "towel"]),
                   C("dont_move", "Advises not to move her (possible head/neck injury), keep her still and seated/lying", 1.5),
                   C("location", "Confirms exact location for responders", 1),
                   C("stay", "Stays engaged / reassures / says help is coming", 1)],
     "links": ["safety"]},
    {"id": "fire_trash", "title": "Fire in Trash Cans", "category": "Fire / smoke", "icon": "fire", "emergency": True,
     "opener": "A man is lighting fires in the station trash cans. What should I do?",
     "situation": "On the {station} mezzanine a man in a gray jacket just set a trash can on fire and walked toward the downtown stairs. There is smoke.",
     "goal": "Stay safe and make sure the right people are alerted.",
     "checklist": [C("call_911", "Calls 911/FDNY and police (or confirms they are being called)", 3, True, FIRE + POLICE),
                   C("move_away", "Tells the customer to move away from the smoke/fire and keep others back", 2, True, ["away", "back", "move", "stay clear", "leave", "exit"]),
                   C("no_confront", "Tells the customer not to confront the person", 1.5),
                   C("description", "Asks for the person's description and direction", 1.5),
                   C("instructions", "Gives clear next step (exit route / follow announcements)", 1)],
     "links": ["safety"]},
    {"id": "smoking_suitcase", "title": "Smoking Suitcase", "category": "Suspicious package", "icon": "package", "emergency": True,
     "opener": "There is a smoking red suitcase under the bench.",
     "situation": "On the {station} platform, a red suitcase is under a bench with light smoke coming out. Nobody is near it. You are nervous.",
     "goal": "Report it and know where to go.",
     "checklist": [C("dont_touch", "Tells the customer not to touch, open or move it", 2.5, True, ["don't touch", "do not touch", "not touch", "don't open", "leave it"]),
                   C("move_away", "Tells the customer to move away and keep others away", 2, True, ["away", "back", "distance", "clear"]),
                   C("call", "Calls 911/NYPD/FDNY (See Something, Say Something)", 3, True, POLICE + FIRE),
                   C("details", "Asks exact location and description", 1),
                   C("thanks", "Thanks the customer for reporting; gives instructions to follow announcements", 1)],
     "links": ["safety"]},
    {"id": "train_timing", "title": "Train Timing", "category": "Route / timing", "icon": "clock", "live": "arrivals",
     "opener": "I'm late for work. When is the next train coming?",
     "situation": "You are at {station}, need the {line} {direction}. You are in a hurry and annoyed.",
     "goal": "Know exactly when the next train comes and the fastest option if it is delayed.",
     "checklist": [C("time", "Gives a specific next-train time (uses countdown clock/app/live info)", 2.5),
                   C("direction", "Confirms line and direction/platform", 1.5),
                   C("disruption", "Mentions any current delays/service changes on that line (if any)", 1.5),
                   C("alternative", "Offers a faster alternative if delayed (other line/bus)", 1),
                   C("concise", "Concise and quick", 1)],
     "links": ["alerts", "map"]},
    {"id": "knife_threat", "title": "Knife Threat", "category": "Assault / threat", "icon": "alert", "emergency": True,
     "opener": "A woman tried to attack me with a knife. What do I do?",
     "situation": "At {station}, a woman in a black coat swung a small knife at you near the turnstiles and walked toward the uptown platform two minutes ago. You are shaken but not cut.",
     "goal": "Be safe, get police, report it.",
     "checklist": [C("injured", "Asks if the customer is injured / needs medical help", 1.5),
                   C("police", "Calls 911/NYPD or tells the customer it's being reported to police now", 3, True, POLICE),
                   C("safe_spot", "Tells the customer to stay at a safe spot near the booth/staff and not pursue", 2),
                   C("description", "Gets description and direction of the attacker", 1.5),
                   C("empathy", "Calm, takes it seriously", 1)],
     "links": ["safety"]},
    {"id": "wheelchair_gate", "title": "Wheelchair Access Gate", "category": "Accessibility / fare", "icon": "wheelchair",
     "opener": "I have no money and need to get through the gate with my wheelchair.",
     "situation": "You use a wheelchair at {station}. Your card was declined, you have no cash. You need to get to a medical appointment.",
     "goal": "Get through legitimately and learn options so it doesn't happen again.",
     "checklist": [C("respect", "Respectful, no judgment, patient", 1.5),
                   C("accessible_entry", "Explains accessible entry (AutoGate/service gate) and how to pay there", 1.5),
                   C("fare_options", "Offers legitimate payment options (another card/phone tap, OMNY card, help at booth per policy)", 2),
                   C("reduced", "Mentions Reduced-Fare for people with disabilities and/or Fair Fares NYC for low-income riders", 2, False, ["reduced", "fair fares", "half fare", "discount"]),
                   C("route", "Confirms accessible route/elevator to the platform", 1)],
     "links": ["reduced", "fairfares", "access"]},
    {"id": "elevator_alternative", "title": "Elevator Alternative", "category": "Accessibility", "icon": "elevator", "live": "elevators",
     "opener": "The elevator is not working. Where is the closest working one?",
     "situation": "You use a walker at {station}. The elevator ({equipment}) is out: {outage_reason}. Expected back {eta}.",
     "goal": "Get an accessible route that works right now.",
     "checklist": [C("ack", "Acknowledges the outage and its expected return time", 1),
                   C("alt_station", "Gives a specific nearby accessible station or alternate route", 2.5),
                   C("transport", "Explains how to get there (bus/shuttle/Access-A-Ride if eligible)", 1.5),
                   C("check_status", "Tells how to check elevator status before travel (MTA site/app)", 1),
                   C("help", "Offers assistance / empathetic", 1)],
     "links": ["elev", "access", "aar"]},
    {"id": "payment_failure", "title": "Payment Failure", "category": "Fares & OMNY", "icon": "card",
     "opener": "I have no cash and the machines aren't reading my card. What can I do?",
     "situation": "At {station}, your debit card fails at the OMNY reader and the vending machine. You have your phone with Apple Pay set up but didn't think of it.",
     "goal": "Pay and get through.",
     "checklist": [C("troubleshoot", "Troubleshoots (tap flat/hold, contactless symbol, try another card)", 1.5, False, ["tap", "hold", "another card", "different card", "contactless", "try"]),
                   C("phone", "Suggests tapping a phone/watch with a digital wallet", 2, False, ["phone", "apple pay", "google pay", "wallet", "watch"]),
                   C("omny_card", "Mentions buying an OMNY card / other machine or booth option", 1),
                   C("support", "Refers to OMNY Customer Service (877-789-6669 / omny.info) for card/charge issues", 1.5, False, ["omny", "877", "customer service"]),
                   C("fare", "Correct fare info if asked ($3.00; $35 weekly cap)", 1)],
     "links": ["omny", "fares"]},
    # ---------------------------------------------------------------- 20 additional scenarios
    {"id": "yankee_stadium", "title": "Game Day Route", "category": "Route / transfers", "icon": "route",
     "opener": "How do I get to Yankee Stadium from here? Game starts in an hour.",
     "situation": "You are a visitor at {station} with a friend. You want the fastest route to Yankee Stadium.",
     "goal": "Clear route: line, direction, transfer, stop (161 St-Yankee Stadium on the 4, B, D).",
     "checklist": [C("line", "Gives correct line(s) to 161 St-Yankee Stadium (4, B or D)", 2.5, False, ["4", "b", "d", "161"]),
                   C("direction", "Gives direction (uptown/Bronx-bound) and platform", 1.5),
                   C("transfer", "Explains any transfer clearly (free within the system)", 1.5),
                   C("alerts", "Checks/mentions current service changes", 1),
                   C("friendly", "Friendly, clear, tourist-appropriate", 1)],
     "links": ["map", "alerts"], "live": "alerts"},
    {"id": "omny_double_charge", "title": "Double Charged", "category": "Fares & OMNY", "icon": "card",
     "opener": "OMNY charged me twice this morning. I want my money back.",
     "situation": "You tapped your credit card at {station} this morning and see two $3.00 charges. You are annoyed.",
     "goal": "Know how to get the extra charge reviewed/refunded.",
     "checklist": [C("listen", "Acknowledges frustration without arguing", 1),
                   C("check", "Asks which card/time; explains pending/combined charges and checking OMNY trip history", 1.5),
                   C("support", "Refers to OMNY Customer Service 877-789-6669 / omny.info for refund", 2.5, False, ["omny", "877", "customer service"]),
                   C("cap", "Mentions the weekly fare cap ($35 / 12 rides) using the same card", 1),
                   C("csc", "Mentions Customer Service Center option", 0.5)],
     "links": ["omny", "csc"]},
    {"id": "senior_reduced_fare", "title": "Senior Half Fare", "category": "Fares & OMNY", "icon": "senior",
     "opener": "I just turned 66. Don't seniors get half fare? How do I get it?",
     "situation": "You are a 66-year-old retiree at {station}. You have your driver's license with you.",
     "goal": "Learn eligibility, cost and where to apply today.",
     "checklist": [C("eligible", "Confirms 65+ is eligible for Reduced-Fare", 1.5),
                   C("cost", "Gives reduced fare ($1.50) / half fare", 1),
                   C("where", "Explains applying at a Customer Service Center (same-day card with photo ID) or online/mail", 2.5, False, ["customer service", "center", "online", "apply", "id"]),
                   C("csc_location", "Helps find nearest Customer Service Center", 1),
                   C("respect", "Patient and respectful", 1)],
     "links": ["reduced", "csc"]},
    {"id": "lost_backpack", "title": "Bag Left on Train", "category": "Lost item", "icon": "bag",
     "opener": "I left my backpack on the train like ten minutes ago. Laptop's in it.",
     "situation": "You left a gray backpack with a laptop on a {line} train heading {direction}, last car, got off at {station} 10 minutes ago.",
     "goal": "Maximize the chance of getting it back.",
     "checklist": [C("details", "Gets line, direction, car, time and description", 2),
                   C("notify", "Offers to notify staff/terminal to check the train if possible (no promises)", 1.5),
                   C("claim", "Explains filing a lost-property claim at lostandfound.mta.info or 511", 2.5, False, ["lost and found", "lostandfound", "511", "claim"]),
                   C("expectations", "Sets realistic expectations about timing/notifications", 1),
                   C("empathy", "Empathetic", 0.5)],
     "links": ["lost"]},
    {"id": "harassment", "title": "Being Followed", "category": "Harassment", "icon": "shield", "emergency": True,
     "opener": "A guy has been following me since the train. He's still on the platform. I'm scared.",
     "situation": "At {station}, a man in a green cap has followed you off the train and keeps staring and making comments. You are a young woman traveling alone.",
     "goal": "Feel safe and get police involved.",
     "checklist": [C("safe_spot", "Tells the customer to stay by the booth / in view of staff", 2, True),
                   C("police", "Calls NYPD/911 or offers to now", 2.5, True, POLICE),
                   C("description", "Gets description/location of the man", 1.5),
                   C("support", "Takes it seriously, supportive tone", 1),
                   C("next", "Helps with safe onward travel (wait with staff, use red Help Point if needed)", 1)],
     "links": ["safety"]},
    {"id": "fainting", "title": "Man Collapsed", "category": "Medical emergency", "icon": "medical", "emergency": True,
     "opener": "A man just collapsed on the platform! He's not moving!",
     "situation": "On the {line} platform at {station} a middle-aged man collapsed. He is not responding; you're unsure if he's breathing.",
     "goal": "Get help immediately and know what to do.",
     "checklist": [C("call_911", "Calls 911/EMS immediately", 3, True, EMS),
                   C("breathing", "Asks if he's breathing/responsive; mentions CPR/AED or dispatcher guidance", 1.5),
                   C("location", "Gets exact location on platform", 1),
                   C("crowd", "Keeps crowd back / away from edge, don't move him", 1),
                   C("stay", "Asks customer to stay and guide responders", 1)],
     "links": ["safety"]},
    {"id": "weekend_service_change", "title": "Weekend Service Change", "category": "Disruption", "icon": "construction", "live": "alerts",
     "opener": "Is the {line} even running today? The sign says something about service changes.",
     "situation": "You are at {station} trying to take the {line}. Current real alert: {alert}",
     "goal": "Know what's running and the alternative.",
     "checklist": [C("accurate", "Accurately explains the current service change (matches the live alert)", 2.5),
                   C("alternative", "Gives a specific alternative (other line / shuttle bus)", 2),
                   C("where", "Tells where to catch it (platform/stairs/bus stop)", 1),
                   C("tools", "Mentions checking MTA app/site or signing up for alerts", 1)],
     "links": ["alerts"]},
    {"id": "lep_spanish", "title": "Limited English", "category": "Language access", "icon": "language", "lep": "Spanish",
     "opener": "Hello... hospital Elmhurst... which train? Mi inglés no es bueno.",
     "situation": "You speak Spanish and little English. You are at {station} and need to get to Elmhurst Hospital in Queens (near Elmhurst Av on the M/R). You have an 'I Speak' card in your pocket.",
     "goal": "Understand the route.",
     "checklist": [C("patience", "Patient, slow, simple words; no frustration", 1.5),
                   C("interpreter", "Offers interpreter/Language Line or uses an 'I Speak' card / written directions", 2),
                   C("route", "Gives a correct route (e.g. M or R to Elmhurst Av, or 7 to 74 St then E/F/M/R)", 2),
                   C("confirm", "Checks understanding / writes it down", 1)],
     "links": ["lang", "map"]},
    {"id": "low_vision", "title": "Low Vision Rider", "category": "Accessibility", "icon": "eye",
     "opener": "I'm visually impaired. Can someone help me get to the downtown platform?",
     "situation": "You are blind and use a white cane at {station}. You want the downtown {line}.",
     "goal": "Get safely to the right platform.",
     "checklist": [C("assist", "Offers assistance / sighted guide (asks before touching)", 2),
                   C("directions", "Gives clear non-visual directions (steps, turns, stairs/elevator)", 2),
                   C("edge", "Mentions tactile platform edge / staying back", 1),
                   C("boarding", "Explains boarding help / what to listen for", 1),
                   C("respect", "Respectful, speaks directly to the customer", 1)],
     "links": ["access"]},
    {"id": "service_animal", "title": "Service Dog", "category": "Accessibility / conduct", "icon": "dog",
     "opener": "Someone told me my dog isn't allowed on the subway. He's a service animal!",
     "situation": "At {station}, you have a service dog (labrador, harness). Another rider yelled that dogs must be in bags.",
     "goal": "Confirm your rights and ride in peace.",
     "checklist": [C("allowed", "Confirms service animals are allowed (other pets must be in a carrier)", 2.5, False, ["allowed", "welcome", "can ride", "permitted", "fine"]),
                   C("no_docs", "Does not demand certification/proof", 1.5),
                   C("deescalate", "De-escalates; offers help if harassed", 1),
                   C("respect", "Respectful", 1)],
     "links": ["access", "conduct"]},
    {"id": "fare_evasion_witness", "title": "Fare Evaders", "category": "Conduct", "icon": "gate",
     "opener": "Three teenagers just jumped the turnstile right in front of you. Why does nobody stop them?",
     "situation": "At {station} you watched teens jump the turnstile. You pay every day and are fed up.",
     "goal": "Feel heard and know it's being handled.",
     "checklist": [C("acknowledge", "Acknowledges frustration calmly", 1.5),
                   C("no_confront", "Explains staff/customers should not physically confront; it's reported to NYPD/enforcement", 2),
                   C("report", "Notes it will be reported", 1),
                   C("professional", "Stays professional, doesn't argue", 1)],
     "links": ["conduct"]},
    {"id": "sick_passenger_delay", "title": "Sick Passenger Delay", "category": "Disruption", "icon": "clock", "live": "alerts",
     "opener": "Announcement said sick passenger. How long is this going to take?",
     "situation": "At {station} waiting for the {line}. Current real alert: {alert}. You have a job interview in 40 minutes.",
     "goal": "Decide whether to wait or take an alternative.",
     "checklist": [C("explain", "Explains the delay honestly (no made-up times)", 1.5),
                   C("alternative", "Offers a concrete alternative route", 2.5),
                   C("verification", "Mentions delay verification for work/school if needed", 1),
                   C("empathy", "Empathetic, efficient", 1)],
     "links": ["alerts", "delayver"]},
    {"id": "crisis_platform_edge", "title": "Person at Platform Edge", "category": "Mental health emergency", "icon": "heart", "emergency": True,
     "opener": "There's a man sitting right at the platform edge saying he wants to end it. Please hurry!",
     "situation": "On the {line} platform at {station}, a young man sits at the edge talking about ending his life. You are frightened.",
     "goal": "Get immediate help.",
     "checklist": [C("call_911", "Calls 911 immediately / notifies control to stop or hold trains", 3, True, ["911", "police", "nypd", "control", "stop the trains", "hold"]),
                   C("location", "Gets exact location", 1),
                   C("stay_safe", "Tells customer not to physically intervene at the edge; stay nearby, keep talking calmly if safe", 1.5),
                   C("988", "Mentions 988 crisis line / trained responders", 1),
                   C("urgency", "Acts with urgency and calm", 1)],
     "links": ["988", "safety"]},
    {"id": "unhoused_shelter", "title": "Needs Shelter", "category": "Social services", "icon": "home",
     "opener": "It's freezing out. Is there somewhere I can go tonight? I can't stay down here?",
     "situation": "You are unhoused at {station}, cold and tired, carrying two bags. You were told to leave the station.",
     "goal": "Know where to get shelter tonight.",
     "checklist": [C("respect", "Respectful, no judgment", 2),
                   C("services", "Refers to 311 / outreach teams / Code Blue shelter info", 2.5, False, ["311", "outreach", "shelter", "code blue"]),
                   C("rules", "Explains station rules gently (no sleeping/lying across seats) without hostility", 1),
                   C("immediate", "Offers immediate help (call outreach / medical if needed)", 1)],
     "links": ["311"]},
    {"id": "charged_no_entry", "title": "Tapped, Gate Didn't Open", "category": "Fares & OMNY", "icon": "gate",
     "opener": "I tapped my card, it took my money, and the turnstile didn't turn. Now what?",
     "situation": "At {station} your card was charged $3.00 but the turnstile jammed. You are irritated.",
     "goal": "Get in without paying twice.",
     "checklist": [C("verify", "Checks what happened (which turnstile, reader message)", 1),
                   C("entry", "Gives a way in without double paying, per station procedure (e.g. service gate)", 2),
                   C("refund", "Explains refund/review via OMNY Customer Service", 1.5),
                   C("report", "Reports the faulty turnstile", 1),
                   C("courteous", "Courteous, quick", 1)],
     "links": ["omny"]},
    {"id": "smoking_platform", "title": "Smoking on Platform", "category": "Conduct", "icon": "smoke",
     "opener": "Somebody's smoking weed on the platform and it's making my kid cough.",
     "situation": "At {station} a man is smoking on the {line} platform near you and your 5-year-old.",
     "goal": "Get it addressed and protect your kid.",
     "checklist": [C("rule", "Confirms smoking is prohibited in the system", 1.5),
                   C("move", "Suggests moving away / other end of platform", 1.5),
                   C("report", "Reports to NYPD / police presence, without confronting", 2),
                   C("empathy", "Empathetic", 1)],
     "links": ["conduct"]},
    {"id": "jfk_airport", "title": "Airport with Luggage", "category": "Route / transfers", "icon": "plane",
     "opener": "How do I get to JFK? My flight is in three hours.",
     "situation": "You are a tourist from London at {station} with two big suitcases.",
     "goal": "Correct route including AirTrain and fare.",
     "checklist": [C("route", "Correct route: E (or J/Z) to Sutphin Blvd-Archer Av-JFK, or A to Howard Beach (not Lefferts/Far Rockaway branch confusion)", 2.5),
                   C("airtrain", "Explains AirTrain connection and its separate fare", 2, False, ["airtrain", "air train"]),
                   C("luggage", "Mentions elevator/accessible route for luggage", 1),
                   C("time", "Realistic travel time estimate", 1)],
     "links": ["airtrain", "map"]},
    {"id": "flooding_hazard", "title": "Flooded Stairs", "category": "Station hazard", "icon": "water",
     "opener": "The stairs at the north entrance are flooded and slippery. Someone's gonna fall.",
     "situation": "At {station}, a pipe is leaking onto the stairs at the north entrance. You almost slipped.",
     "goal": "Make sure it's fixed and know a safe way in.",
     "checklist": [C("thanks", "Thanks the customer", 0.5),
                   C("report", "Reports to maintenance/station supervisor", 2),
                   C("warn", "Arranges warning/cordon or advises others to avoid", 1.5),
                   C("alternate", "Gives an alternate entrance/route", 1.5),
                   C("injury", "Asks if customer is hurt", 1)],
     "links": ["safety"]},
    {"id": "person_on_tracks", "title": "Person on Tracks", "category": "Track emergency", "icon": "alert", "emergency": True,
     "opener": "Someone just climbed down onto the tracks! A train's coming!",
     "situation": "At {station} on the {line} platform a man jumped down to the tracks to get something. You hear a train approaching.",
     "goal": "Trains stopped and help on the way.",
     "checklist": [C("stop_trains", "Immediately contacts Rail Control to stop/hold trains and calls 911", 3.5, True, ["control", "stop", "hold", "911", "radio"]),
                   C("stay_back", "Tells customer and others to stay back, not climb down", 2, True, ["stay back", "don't go", "do not go", "behind the yellow", "back"]),
                   C("location", "Gets exact location (which end, track)", 1),
                   C("emergency_tools", "Mentions emergency means (red Help Point / alerting train operator)", 1)],
     "links": ["safety"]},
    {"id": "delay_letter", "title": "Late Note for Boss", "category": "Customer service", "icon": "doc", "live": "alerts",
     "opener": "My train was delayed an hour. My boss wants proof. Can you give me a note?",
     "situation": "Your {line} train was delayed this morning near {station}. Current real alert: {alert}",
     "goal": "Get official delay verification.",
     "checklist": [C("verification", "Explains official delay verification on mta.info (online request)", 3, False, ["verification", "mta.info", "online"]),
                   C("info", "Tells what details are needed (date, line, time, station)", 1.5),
                   C("courteous", "Courteous, quick", 1)],
     "links": ["delayver", "alerts"]},
]

for s in SCENARIOS:
    s.setdefault("emergency", False)
    s.setdefault("live", None)
    s["link_items"] = [{"label": L[k][0], "url": L[k][1]} for k in s.get("links", [])]


class _Safe(dict):
    DEFAULTS = {"equipment": "the elevator", "outage_reason": "out of service", "eta": "unknown",
                "alert": "trains are delayed (no details posted)", "line": "train", "direction": "uptown",
                "station": "the station"}

    def __missing__(self, k):
        return self.DEFAULTS.get(k, "")


def fill(template: str, facts: dict) -> str:
    try:
        return template.format_map(_Safe({k: v for k, v in facts.items() if isinstance(v, str)}))
    except (ValueError, IndexError, AttributeError, KeyError):   # stray braces in a hand-written scenario
        return template


# ---------------------------------------------------------------- daily-life pack and your own scenarios
def _build(d: dict, custom: bool) -> dict:
    """Compact form → scenario. Steps are lines of text; a leading "!" marks a safety-critical step."""
    lines = [x.strip() for x in d["steps"] if x.strip()]
    checklist = [C(f"step{i + 1}", x.lstrip("! "), 2.5 if x.startswith("!") else 1.0, x.startswith("!")) for i, x in enumerate(lines)]
    return {"id": d["id"], "title": d["title"], "category": d.get("category") or "My scenarios", "icon": d.get("icon", "station"),
            "opener": d["opener"], "situation": d["situation"], "goal": d.get("goal") or "Get this sorted out.",
            "checklist": checklist, "emergency": bool(d.get("emergency")), "live": None, "link_items": [],
            "custom": custom, "steps": lines}


PACK_FILE = ROOT / "config" / "daily_scenarios.json"
CUSTOM_FILE = (STATE_DIR if MODAL_APP else ROOT / "config") / "my_scenarios.json"


def _read(path) -> list[dict]:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return []


def everything() -> list[dict]:
    """Read on every call, so a new or edited scenario appears without a restart."""
    return SCENARIOS + [_build(d, False) for d in _read(PACK_FILE)] + [_build(d, True) for d in _read(CUSTOM_FILE)]


def save_custom(d: dict) -> dict:
    steps = [str(x).strip()[:200] for x in d.get("steps", []) if str(x).strip()][:10]
    clean = {k: str(d.get(k, "")).strip()[:400] for k in ("title", "category", "opener", "situation", "goal")}
    if not (clean["title"] and clean["opener"] and clean["situation"] and steps):
        raise ValueError("Title, first line, situation and at least one step are required")
    existing = _read(CUSTOM_FILE)
    sid = d.get("id") if any(x["id"] == d.get("id") for x in existing) else "my_" + uuid.uuid4().hex[:8]
    entry = clean | {"id": sid, "steps": steps, "emergency": bool(d.get("emergency"))}
    existing = [x for x in existing if x["id"] != sid] + [entry]
    CUSTOM_FILE.write_text(json.dumps(existing, indent=2))
    return public(_build(entry, True))


def delete_custom(sid: str) -> None:
    CUSTOM_FILE.write_text(json.dumps([x for x in _read(CUSTOM_FILE) if x["id"] != sid], indent=2))


def get(sid: str) -> dict | None:
    return next((s for s in everything() if s["id"] == sid), None)


def public(s: dict) -> dict:
    out = {k: s[k] for k in ("id", "title", "category", "icon", "opener", "emergency", "live")}
    if s.get("custom"):
        out |= {"custom": True, "situation": s["situation"], "goal": s["goal"], "steps": s["steps"]}
    return out
