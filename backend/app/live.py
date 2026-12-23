"""Live MTA data (public feeds, no API key): service alerts, elevator outages, real-time arrivals.
Everything is cached briefly; if the network is down, scenarios fall back to scripted details."""
from __future__ import annotations

import csv
import random
import threading
import time
from pathlib import Path

import httpx

BASE = "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds"
ALERTS_URL = f"{BASE}/camsys%2Fsubway-alerts.json"
ENE_URL = f"{BASE}/nyct%2Fnyct_ene.json"
FEEDS = {**{r: "nyct%2Fgtfs-ace" for r in "ACEH"}, **{r: "nyct%2Fgtfs-bdfm" for r in "BDFM"}, "G": "nyct%2Fgtfs-g",
         "J": "nyct%2Fgtfs-jz", "Z": "nyct%2Fgtfs-jz", **{r: "nyct%2Fgtfs-nqrw" for r in "NQRW"}, "L": "nyct%2Fgtfs-l",
         **{r: "nyct%2Fgtfs" for r in "1234567"}, "S": "nyct%2Fgtfs", "GS": "nyct%2Fgtfs"}

ROUTE_COLORS = {**{r: "#EE352E" for r in "123"}, **{r: "#00933C" for r in "456"}, "7": "#B933AD",
                **{r: "#0039A6" for r in "ACE"}, **{r: "#FF6319" for r in "BDFM"}, "G": "#6CBE45",
                **{r: "#996633" for r in "JZ"}, "L": "#A7A9AC", **{r: "#FCCC0A" for r in "NQRW"}, "S": "#808183",
                "GS": "#808183", "SI": "#0039A6"}

# Busy stations: (key, display name, [(GTFS parent stop id, routes)])
STATIONS = [
    ("times_sq", "Times Sq-42 St", [("127", "123"), ("725", "7"), ("R16", "NQRW")]),
    ("grand_central", "Grand Central-42 St", [("631", "456"), ("723", "7")]),
    ("union_sq", "14 St-Union Sq", [("635", "456"), ("L03", "L"), ("R20", "NQRW")]),
    ("herald_sq", "34 St-Herald Sq", [("D17", "BDFM"), ("R17", "NQRW")]),
    ("penn", "34 St-Penn Station", [("128", "123"), ("A28", "ACE")]),
    ("columbus", "59 St-Columbus Circle", [("125", "1"), ("A24", "ACBD")]),
    ("fulton", "Fulton St", [("229", "23"), ("418", "45"), ("A38", "AC"), ("M22", "JZ")]),
    ("barclays", "Atlantic Av-Barclays Ctr", [("235", "2345"), ("D24", "BQ"), ("R31", "DNR")]),
    ("jackson_hts", "Jackson Hts-Roosevelt Av", [("G14", "EFMR"), ("710", "7")]),
    ("yankee", "161 St-Yankee Stadium", [("414", "4"), ("D11", "BD")]),
    ("jay_st", "Jay St-MetroTech", [("A41", "ACF"), ("R29", "R")]),
    ("lex_125", "125 St", [("621", "456")]),
    ("flushing", "Flushing-Main St", [("701", "7")]),
    ("court_sq", "Court Sq", [("719", "7"), ("G22", "G"), ("F09", "EM")]),
    ("bway_jct", "Broadway Junction", [("A51", "AC"), ("J27", "JZ"), ("L22", "L")]),
    ("bedford", "Bedford Av", [("L08", "L")]),
    ("w4", "W 4 St-Wash Sq", [("A32", "ACEBDFM")]),
    ("96_st", "96 St", [("120", "123")]),
]
STATION_BY_KEY = {k: {"key": k, "name": n, "stops": s} for k, n, s in STATIONS}

_cache: dict[str, tuple[float, object]] = {}
_lock = threading.Lock()
_busy: set[str] = set()
_status = {"ok": None, "last_error": None, "last_fetch": None}


def _fetch(url: str, binary: bool):
    try:
        r = httpx.get(url, timeout=8, headers={"User-Agent": "station-agent-trainer"})
        r.raise_for_status()
        val = r.content if binary else r.json()
        with _lock:
            _cache[url] = (time.time(), val)
        _status.update(ok=True, last_fetch=time.strftime("%H:%M:%S"), last_error=None)
        return val
    except Exception as e:  # offline or feed error → stale cache or None
        _status.update(ok=False, last_error=f"{type(e).__name__}: {e}"[:200])
        with _lock:
            return _cache.get(url, (0, None))[1]
    finally:
        _busy.discard(url)


def _get(url: str, ttl: int, binary: bool = False):
    """Never make the trainee wait for a refresh: serve what we have and update it in the background."""
    with _lock:
        hit = _cache.get(url)
    if hit is None:
        return _fetch(url, binary)
    if time.time() - hit[0] >= ttl and url not in _busy:
        _busy.add(url)
        threading.Thread(target=_fetch, args=(url, binary), daemon=True).start()
    return hit[1]


def status() -> dict:
    return dict(_status)


# ---------------------------------------------------------------- alerts
def alerts() -> list[dict]:
    data = _get(ALERTS_URL, 60) or {}
    now = time.time()
    out = []
    for ent in data.get("entity", []):
        a = ent.get("alert", {})
        periods = a.get("active_period", [])
        active = not periods or any(int(p.get("start", 0)) <= now <= int(p.get("end", 10**12)) for p in periods)
        if not active:
            continue
        routes = sorted({ie.get("route_id") for ie in a.get("informed_entity", []) if ie.get("route_id")})
        header = next((t["text"] for t in a.get("header_text", {}).get("translation", []) if t.get("language") == "en"), "")
        desc = next((t["text"] for t in a.get("description_text", {}).get("translation", []) if t.get("language") == "en"), "")
        kind = a.get("transit_realtime.mercury_alert", {}).get("alert_type", "")
        if header and routes:
            out.append({"id": ent.get("id"), "routes": routes, "type": kind, "header": header.strip(),
                        "description": desc.strip()[:500]})
    return out


def alerts_for(routes: list[str]) -> list[dict]:
    rs = set(routes)
    return [a for a in alerts() if rs & set(a["routes"])]


# ---------------------------------------------------------------- elevators
def elevator_outages() -> list[dict]:
    data = _get(ENE_URL, 120) or []
    return [d for d in data if d.get("equipmenttype") == "EL" and d.get("isupcomingoutage") == "N"]


def outages_at(name: str) -> list[dict]:
    key = name.lower().split("-")[0].strip()
    return [o for o in elevator_outages() if o.get("station", "").lower().startswith(key)]


# ---------------------------------------------------------------- arrivals
_stop_names: dict[str, str] = {}


def stop_names() -> dict[str, str]:
    if not _stop_names:
        p = Path(__file__).resolve().parents[2] / "data" / "gtfs" / "stops.txt"
        if p.exists():
            with p.open() as f:
                for row in csv.DictReader(f):
                    _stop_names[row["stop_id"]] = row["stop_name"]
    return _stop_names


def _feed(route: str):
    from google.transit import gtfs_realtime_pb2
    raw = _get(f"{BASE}/{FEEDS.get(route, 'nyct%2Fgtfs')}", 30, binary=True)
    if not raw:
        return None
    msg = gtfs_realtime_pb2.FeedMessage()
    msg.ParseFromString(raw)
    return msg


def arrivals(station_key: str, limit: int = 3) -> list[dict]:
    st = STATION_BY_KEY.get(station_key)
    if not st:
        return []
    now = time.time()
    groups: dict[tuple, list[int]] = {}
    feeds_done = set()
    wanted = {sid: routes for sid, routes in st["stops"]}
    for sid, routes in st["stops"]:
        for route in routes:
            fid = FEEDS.get(route, "nyct%2Fgtfs")
            if fid in feeds_done:
                continue
            feeds_done.add(fid)
            msg = _feed(route)
            if msg is None:
                continue
            for e in msg.entity:
                if not e.HasField("trip_update"):
                    continue
                rid = e.trip_update.trip.route_id
                for u in e.trip_update.stop_time_update:
                    base, d = u.stop_id[:-1], u.stop_id[-1:]
                    if base in wanted and rid in wanted[base] + ("S" if "S" in wanted[base] else ""):
                        t = u.arrival.time or u.departure.time
                        if t and t >= now - 20:
                            groups.setdefault((rid, d), []).append(int((t - now) // 60))
    out = []
    for (rid, d), mins in sorted(groups.items()):
        out.append({"route": rid, "color": ROUTE_COLORS.get(rid, "#808183"),
                    "direction": "Uptown / northbound" if d == "N" else "Downtown / southbound",
                    "minutes": sorted(max(0, m) for m in mins)[:limit]})
    return out


def station_panel(station_key: str) -> dict:
    st = STATION_BY_KEY[station_key]
    routes = sorted({r for _, rs in st["stops"] for r in rs})
    return {"key": station_key, "name": st["name"], "routes": [{"route": r, "color": ROUTE_COLORS.get(r, "#808183")} for r in routes],
            "arrivals": arrivals(station_key), "alerts": alerts_for(routes)[:6], "elevator_outages": [
                {"equipment": o.get("equipment"), "serving": o.get("serving"), "reason": o.get("reason"),
                 "eta": o.get("estimatedreturntoservice"), "lines": o.get("trainno")} for o in outages_at(st["name"])],
            "updated": time.strftime("%H:%M:%S"), "live_ok": _status["ok"]}


# ---------------------------------------------------------------- scenario binding
def bind(scenario: dict, rng: random.Random | None = None) -> dict:
    """Pick a real station/line/alert/outage for the scenario. Returns facts for the customer + judge."""
    r = rng or random.Random()
    sid = scenario["id"]
    station_key = r.choice(list(STATION_BY_KEY))
    if sid == "yankee_stadium":
        station_key = r.choice(["times_sq", "grand_central", "union_sq", "herald_sq"])
    if sid == "jfk_airport":
        station_key = r.choice(["penn", "times_sq", "w4", "jay_st"])
    if sid == "lep_spanish":
        station_key = r.choice(["times_sq", "jackson_hts", "herald_sq", "union_sq"])
    facts: dict = {"live_used": False}
    alert = None
    if scenario.get("live") == "alerts":
        cands = [a for a in alerts() if any(rt in "".join(rs for _, rs in s["stops"]) for s in STATION_BY_KEY.values()
                                              for rt in a["routes"]) and a["type"] in ("Delays", "Planned - Part Suspended",
                 "Planned - Stops Skipped", "Planned - Express to Local", "Planned - Local to Express", "Reduced Service",
                 "Some Delays", "Severe Delays", "Planned - Trains Rerouted", "Part Suspended", "Planned - Suspended",
                 "Station Notice", "Trains Rerouted", "Planned Work")] or alerts()
        if cands:
            alert = r.choice(cands)
            route = r.choice(alert["routes"])
            served = [k for k, s in STATION_BY_KEY.items() if any(route in rs for _, rs in s["stops"])]
            if served and sid not in ("yankee_stadium",):
                station_key = r.choice(served)
            facts.update(live_used=True, alert=alert["header"], alert_detail=alert["description"], line=route)
    st = STATION_BY_KEY[station_key]
    routes = [rt for _, rs in st["stops"] for rt in rs]
    line = facts.get("line") or r.choice(routes)
    direction = r.choice(["uptown", "downtown"])
    facts.update(station=st["name"], station_key=station_key, line=line, direction=direction)
    if scenario.get("live") == "arrivals":
        arr = [a for a in arrivals(station_key) if a["route"] == line]
        if arr:
            pick = next((a for a in arr if direction[:2].lower() in a["direction"].lower()), arr[0])
            facts.update(live_used=True, arrivals=f"next {line} {pick['direction']}: {', '.join(str(m) for m in pick['minutes'])} min")
    if scenario.get("live") == "elevators":
        outs = elevator_outages()
        named = [o for o in outs if any(o.get("station", "").lower().startswith(s["name"].lower().split("-")[0])
                                          for s in STATION_BY_KEY.values())] or outs
        if named:
            o = r.choice(named)
            facts.update(live_used=True, station=o.get("station"), station_key=next(
                (k for k, s in STATION_BY_KEY.items() if o.get("station", "").lower().startswith(s["name"].lower().split("-")[0])),
                station_key), line=(o.get("trainno") or line).split("/")[0], equipment=o.get("equipment"),
                outage_reason=(o.get("reason") or "out of service").lower(), eta=o.get("estimatedreturntoservice") or "unknown",
                serving=o.get("serving"))
    return facts
