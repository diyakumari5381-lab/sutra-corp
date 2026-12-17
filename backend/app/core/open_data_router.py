"""Free Open-Data Query Router: Fuzzy Vault Lookup, Asia/Kolkata IST Clock, Open-Meteo Weather, Wikipedia/Wikidata/PubChem/arXiv (0 Paid API Keys)."""
from __future__ import annotations

import datetime as dt
import difflib
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

try:
    from zoneinfo import ZoneInfo
except ImportError:
    ZoneInfo = None  # type: ignore


_TYPO_AND_CHEM_ALIASES: dict[str, tuple[str, str]] = {
    "h20": ("h2o", "water"),
    "h2o": ("h2o", "water"),
    "water": ("water", "H2O"),
    "paani": ("water", "H2O"),
    "jal": ("water", "H2O"),
    "c02": ("co2", "carbon dioxide"),
    "co2": ("co2", "carbon dioxide"),
    "nacl": ("nacl", "sodium chloride"),
    "namak": ("nacl", "sodium chloride"),
    "ch4": ("ch4", "methane"),
    "nh3": ("nh3", "ammonia"),
    "h2so4": ("h2so4", "sulfuric acid"),
    "hcl": ("hcl", "hydrochloric acid"),
    "o2": ("o2", "oxygen"),
    "n2": ("n2", "nitrogen"),
}

_WMO_WEATHER_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

_QUESTION_NOISE_RE = re.compile(
    r"\b(?:what|is|are|was|were|the|of|in|on|at|to|for|about|tell|me|explain|define|"
    r"who|where|when|why|how|which|does|do|located|situated|"
    r"kya|kaha|kahan|kha|kidhar|kaun|kon|kab|kaise|"
    r"kitna|kitni|kitne|batao|bataiye|bataye|ke|ki|ka|ko|se|mein|me|hai|hain|hota|hoti|"
    r"kehte|bolte|jankari|meaning|formula|weight|capital|population|location|weather|mausam|temperature|temp|taapman|tapman)\b",
    re.IGNORECASE,
)


def _ist_now() -> dt.datetime:
    if ZoneInfo is not None:
        try:
            return dt.datetime.now(ZoneInfo("Asia/Kolkata"))
        except Exception:
            pass
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30), name="IST"))


def _http_get_json(url: str, timeout: float = 4.5) -> Any | None:
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "SUTRA-Corp-ZeroTokenEngine/2.0 (free-open-data-router)"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _http_get_text(url: str, timeout: float = 4.5) -> str | None:
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "SUTRA-Corp-ZeroTokenEngine/2.0 (free-open-data-router)"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return None


def extract_clean_topic(query: str) -> str:
    """Normalizes Hinglish/typos (e.g. 'H20' -> 'water', 'Ranchi kaha hai' -> 'Ranchi')."""
    raw = query.strip()
    lower = raw.lower()
    for token, (_, expanded) in _TYPO_AND_CHEM_ALIASES.items():
        if re.search(rf"\b{re.escape(token)}\b", lower):
            # Keep expanded chemical name cleanly for PubChem / Wikipedia
            cleaned_other = _QUESTION_NOISE_RE.sub(" ", lower)
            cleaned_other = re.sub(r"[^a-z0-9\s]", " ", cleaned_other).strip()
            words = [w for w in cleaned_other.split() if w != token]
            return f"{expanded} {' '.join(words)}".strip() if words else expanded

    stripped = _QUESTION_NOISE_RE.sub(" ", raw)
    stripped = re.sub(r"[^\w\s\-]", " ", stripped)
    stripped = re.sub(r"\s+", " ", stripped).strip()
    return stripped or raw


def is_ist_clock_query(query: str) -> bool:
    lower = query.lower().strip()
    # Avoid hijacking physics/math numeric expressions like "10 s + 5 s" or "thermal time constant"
    if any(ch in lower for ch in ("+", "*", "/", "=")) and re.search(r"\d", lower):
        return False
    if "time constant" in lower:
        return False
    patterns = (
        r"\b(?:current\s+time|what\s+time|time\s+now|time\s+kya|kya\s+time|samay|kitne\s+baje|baje\s+hain|ist\s+time)\b",
        r"\b(?:today'?s?\s+date|current\s+date|what\s+is\s+the\s+date|aaj\s+ki\s+date|aaj\s+tareekh|tareekh|aaj\s+kya\s+din|aaj\s+ka\s+din)\b",
        r"^(?:time|date|samay|ist|time\?|date\?)$",
    )
    return any(re.search(p, lower) for p in patterns)


def resolve_ist_clock(query: str) -> dict[str, Any]:
    now_ist = _ist_now()
    time_12 = now_ist.strftime("%I:%M:%S %p")
    time_24 = now_ist.strftime("%H:%M:%S")
    date_str = now_ist.strftime("%Y-%m-%d")
    day_name = now_ist.strftime("%A")
    unix_ts = round(now_ist.timestamp(), 3)

    is_hi = any(re.search(rf"\b{w}\b", query.lower()) for w in ("samay", "baje", "tareekh", "kya", "aaj", "din"))
    if is_hi:
        answer = f"Abhi Bharat (IST - Asia/Kolkata) mein **{time_12}** ({time_24}) ho rahe hain | Date: **{date_str} ({day_name})**."
    else:
        answer = f"Live India Standard Time (Asia/Kolkata): **{time_12}** ({time_24} IST) | Date: **{date_str} ({day_name})**."

    return {
        "status": "UNIQUE_VERIFIED",
        "answer_text": answer,
        "exact_value": time_24,
        "fp64_value": unix_ts,
        "unit": "SEC",
        "source_label": "Built-in IST Clock (Asia/Kolkata)",
        "details": {
            "handler": "LIVE_IST_CLOCK",
            "timezone": "Asia/Kolkata",
            "ist_time_12h": time_12,
            "ist_time_24h": time_24,
            "ist_date": date_str,
            "weekday": day_name,
            "unix_ts": unix_ts,
        },
    }


def is_weather_query(query: str) -> bool:
    lower = query.lower()
    return any(
        re.search(rf"\b{w}\b", lower)
        for w in ("weather", "mausam", "temperature", "temp", "taapman", "tapman", "forecast", "barish", "humidity")
    )


def _extract_weather_city(query: str) -> str:
    cleaned = _QUESTION_NOISE_RE.sub(" ", query)
    cleaned = re.sub(r"\b(?:live|aaj|today|right now|current|now|please|in|at|city)\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[^A-Za-z\s\-]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if len(cleaned) >= 2 else "New Delhi"


def resolve_open_meteo_weather(query: str, vault: Any, solver: Any) -> dict[str, Any]:
    city_q = _extract_weather_city(query)
    geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(city_q)}&count=1&language=en&format=json"
    geo = _http_get_json(geo_url, timeout=4.5)
    lat, lon, city_name, country = 28.6139, 77.2090, "New Delhi", "India"
    if geo and geo.get("results"):
        r0 = geo["results"][0]
        lat = float(r0.get("latitude", lat))
        lon = float(r0.get("longitude", lon))
        city_name = str(r0.get("name", city_q))
        country = str(r0.get("country", ""))

    fc_url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat:.4f}&longitude={lon:.4f}"
        "&current=temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code&timezone=Asia%2FKolkata"
    )
    fc = _http_get_json(fc_url, timeout=5.0)
    if not fc or "current" not in fc:
        return {
            "status": "UNKNOWN_BOUNDED",
            "answer_text": f"UNKNOWN_BOUNDED: Open-Meteo weather API abhi reachable nahi hai ('{city_q}' live weather unavailable offline).",
            "exact_value": None,
            "fp64_value": None,
            "unit": "NONE",
            "source_label": "Open-Meteo (Offline)",
            "external_api_calls": 1,
            "details": {"handler": "OPEN_METEO_WEATHER", "city": city_q, "error": "Network timeout or offline"},
        }

    cur = fc["current"]
    temp_c = float(cur.get("temperature_2m", 0.0))
    humidity = float(cur.get("relative_humidity_2m", 0.0))
    wind_kmh = float(cur.get("wind_speed_10m", 0.0))
    wcode = int(cur.get("weather_code", 0))
    cond = _WMO_WEATHER_CODES.get(wcode, f"Weather code {wcode}")
    loc_label = f"{city_name}, {country}".strip(", ")

    # FactAuditor / SI8 verification sanity check before saving in Vault
    if -90.0 <= temp_c <= 65.0:
        subj = f"weather_{re.sub(r'[^a-z0-9]+', '_', city_name.lower()).strip('_')}"
        solver.admit_fact(
            vault=vault,
            subject=subj,
            value=f"{temp_c:.1f}",
            unit="CELSIUS",
            source_tier="VERIFIED_FEED",
            summary=f"Open-Meteo live weather for {loc_label}: {temp_c:.1f} C, {cond}, humidity {humidity:.0f}%, wind {wind_kmh:.1f} km/h",
        )

    is_hi = any(re.search(rf"\b{w}\b", query.lower()) for w in ("mausam", "kaisa", "kya", "taapman", "tapman", "kitna"))
    if is_hi:
        answer = (
            f"**{loc_label}** ka live mausam (Open-Meteo): **{temp_c:.1f}°C** | "
            f"Condition: **{cond}** | Humidity: **{humidity:.0f}%** | Wind: **{wind_kmh:.1f} km/h**."
        )
    else:
        answer = (
            f"Live Weather in **{loc_label}** (Open-Meteo): **{temp_c:.1f}°C** | "
            f"{cond} | Humidity: {humidity:.0f}% | Wind: {wind_kmh:.1f} km/h."
        )

    return {
        "status": "UNIQUE_VERIFIED",
        "answer_text": answer,
        "exact_value": f"{temp_c:.1f}",
        "fp64_value": temp_c,
        "unit": "CELSIUS",
        "source_label": "Open-Meteo Live API (Free, No Key)",
        "external_api_calls": 1,
        "details": {
            "handler": "OPEN_METEO_WEATHER",
            "location": loc_label,
            "temperature_c": temp_c,
            "humidity_pct": humidity,
            "wind_kmh": wind_kmh,
            "condition": cond,
        },
    }


def fuzzy_vault_lookup(vault: Any, query: str) -> dict[str, Any] | None:
    """Fuzzy & Hinglish/Typo local Vault matcher before falling back to external open-data APIs."""
    topic = extract_clean_topic(query).lower()
    topic_slug = re.sub(r"[^a-z0-9]+", "_", topic).strip("_")
    q_words = {w for w in re.findall(r"[a-z0-9]+", topic) if len(w) >= 2}
    if not topic_slug:
        return None
    wx_query = is_weather_query(query)

    best_node = None
    best_score = 0.0
    for nid_str, meta in vault.nodes_meta.items():
        if int(vault.active_mask[int(nid_str)]) != 1:
            continue
        k = meta.get("key", "")
        if k.startswith("weather_") and not wx_query:
            continue
        k_stripped = re.sub(r"^(?:wiki|wd)_", "", k)
        k_clean = k_stripped.replace("_", " ")
        ratio = difflib.SequenceMatcher(None, topic, k_clean).ratio()
        k_words = {w for w in k_stripped.split("_") if len(w) >= 2}
        s_words = set(re.findall(r"[a-z0-9]+", meta.get("summary", "").lower()))

        word_overlap = len(q_words & (k_words | s_words)) / max(1, len(q_words))
        key_cov = len(q_words & k_words) / max(1, len(k_words))
        score = max(ratio, word_overlap * 0.75 + key_cov * 0.4)
        if topic_slug == k or topic_slug == k_stripped or (len(topic_slug) >= 4 and topic_slug in k_words):
            score = max(score, 0.92)
        if score > best_score:
            best_score = score
            best_node = meta

    if best_node is not None and best_score >= 0.74:
        return best_node
    return None


def _try_pubchem(topic: str) -> dict[str, Any] | None:
    chem_name = topic.strip()
    for alias, (_, exp) in _TYPO_AND_CHEM_ALIASES.items():
        if alias in chem_name.lower().split():
            chem_name = exp
            break
    url = (
        "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/"
        f"{urllib.parse.quote(chem_name)}/property/MolecularFormula,MolecularWeight,IUPACName/JSON"
    )
    data = _http_get_json(url, timeout=4.5)
    props = (data or {}).get("PropertyTable", {}).get("Properties", [])
    if not props:
        return None
    p = props[0]
    mw = p.get("MolecularWeight")
    formula = p.get("MolecularFormula", chem_name)
    iupac = p.get("IUPACName", "")
    mw_num = float(mw) if mw else 1.0
    return {
        "subject": f"chem_{re.sub(r'[^a-z0-9]+', '_', chem_name.lower()).strip('_')}",
        "value": f"{mw_num:.3f}",
        "unit": "COUNT",
        "source": "PubChem PUG REST",
        "summary": f"{chem_name.title()} (Formula: {formula}, Molar Weight: {mw} g/mol, IUPAC: {iupac})",
        "answer": f"**{chem_name.title()}** (`{formula}`) — Molar Mass: **{mw} g/mol** | IUPAC: `{iupac}` (Verified via PubChem).",
    }


def _try_wikipedia(topic: str) -> dict[str, Any] | None:
    title_slug = urllib.parse.quote(topic.strip().replace(" ", "_"))
    data = _http_get_json(f"https://en.wikipedia.org/api/rest_v1/page/summary/{title_slug}", timeout=4.5)
    if not data or not data.get("extract") or data.get("type") == "disambiguation":
        search_url = (
            "https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=5&srsearch="
            + urllib.parse.quote(topic)
        )
        sr = _http_get_json(search_url, timeout=4.5)
        hits = ((sr or {}).get("query") or {}).get("search", [])
        data = None
        for h in hits:
            hit_title = h.get("title", "")
            if not hit_title:
                continue
            cand = _http_get_json(
                f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(hit_title.replace(' ', '_'))}",
                timeout=4.5,
            )
            if cand and cand.get("extract") and cand.get("type") != "disambiguation":
                data = cand
                break
    if not data or not data.get("extract") or data.get("type") == "disambiguation":
        return None
    title = str(data.get("title", topic))
    extract = str(data["extract"]).strip()
    short_extract = ". ".join(extract.split(". ")[:2]).strip()
    if not short_extract.endswith("."):
        short_extract += "."
    # Extract a clear numeric datum if available, else store verified entity reference = 1 COUNT
    m_num = re.search(r"(-?\d+(?:,\d{3})*(?:\.\d+)?)\s*(km|m|kg|year|million|billion|%)", short_extract, re.IGNORECASE)
    val_str = m_num.group(1).replace(",", "") if m_num else "1"
    unit = "M" if (m_num and m_num.group(2).lower() in ("m", "km")) else ("KG" if m_num and m_num.group(2).lower() == "kg" else "COUNT")
    return {
        "subject": f"wiki_{re.sub(r'[^a-z0-9]+', '_', title.lower()).strip('_')[:48]}",
        "value": val_str,
        "unit": unit,
        "source": "Wikipedia Summary API",
        "summary": f"{title}: {short_extract}"[:450],
        "answer": f"**{title}** (Verified via Wikipedia -> stored in Vault): {short_extract}",
    }


def _try_wikidata(topic: str) -> dict[str, Any] | None:
    url = (
        "https://www.wikidata.org/w/api.php?action=wbsearchentities&language=en&format=json&limit=4&search="
        + urllib.parse.quote(topic)
    )
    data = _http_get_json(url, timeout=4.5)
    hits = (data or {}).get("search", [])
    for h in hits:
        label = str(h.get("label", topic))
        desc = str(h.get("description", "")).strip()
        qid = str(h.get("id", "Q0"))
        if desc and "disambiguation" not in desc.lower():
            return {
                "subject": f"wd_{re.sub(r'[^a-z0-9]+', '_', label.lower()).strip('_')[:48]}",
                "value": "1",
                "unit": "COUNT",
                "source": f"Wikidata ({qid})",
                "summary": f"{label} ({qid}): {desc}",
                "answer": f"**{label}** (`{qid}`, Verified via Wikidata -> stored in Vault): {desc}.",
            }
    return None


def _try_arxiv(topic: str) -> dict[str, Any] | None:
    url = f"https://export.arxiv.org/api/query?search_query=all:{urllib.parse.quote(topic)}&max_results=1"
    xml_txt = _http_get_text(url, timeout=4.5)
    if not xml_txt:
        return None
    try:
        root = ET.fromstring(xml_txt)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        entry = root.find("a:entry", ns)
        if entry is None:
            return None
        title = re.sub(r"\s+", " ", (entry.findtext("a:title", "", ns) or "").strip())
        summary = re.sub(r"\s+", " ", (entry.findtext("a:summary", "", ns) or "").strip())[:260]
        if not title:
            return None
        return {
            "subject": f"arxiv_{re.sub(r'[^a-z0-9]+', '_', topic.lower()).strip('_')[:36]}",
            "value": "1",
            "unit": "COUNT",
            "source": "arXiv Open API",
            "summary": f"{title}: {summary}",
            "answer": f"**{title}** (Verified via arXiv -> stored in Vault): {summary}...",
        }
    except Exception:
        return None


def resolve_open_knowledge(query: str, vault: Any, solver: Any) -> dict[str, Any] | None:
    """
    Free Key-Less Open-Data Fallback (PubChem -> Wikipedia -> Wikidata -> arXiv),
    automatically audited via FactAuditor / DependencyLogicSolver and persisted as a 256-bit SimHash node.
    """
    topic = extract_clean_topic(query)
    if len(topic) < 2:
        return None
    lower = query.lower()

    # Reject obvious sci-fi gibberish / unsearchable probes if desired only after real APIs confirm nothing
    is_chem = any(tok in lower for tok in ("h2o", "h20", "co2", "c02", "nacl", "methane", "benzene", "aspirin", "molecular", "chemistry", "chemical", "acid", "compound"))
    is_research = any(tok in lower for tok in ("paper", "arxiv", "theorem", "research", "quantum mechanics", "relativity"))

    fetched = None
    if is_chem:
        fetched = _try_pubchem(topic) or _try_wikipedia(topic)
    elif is_research:
        fetched = _try_arxiv(topic) or _try_wikipedia(topic)
    else:
        fetched = _try_wikipedia(topic) or _try_wikidata(topic)
        if not fetched:
            fetched = _try_pubchem(topic)

    if not fetched:
        return None

    # Audit & persist through DependencyLogicSolver / FactAuditor
    adm = solver.admit_fact(
        vault=vault,
        subject=fetched["subject"],
        value=fetched["value"],
        unit=fetched["unit"],
        source_tier="VERIFIED_FEED",
        summary=fetched["summary"],
    )
    if adm.status in ("DIMENSIONAL_ERROR", "QUARANTINED_ISOLATED"):
        return {
            "status": adm.status,
            "answer_text": f"[{adm.status}] Fetched claim failed FactAuditor / SI8 verification.",
            "exact_value": adm.exact_str,
            "fp64_value": adm.fp64_value,
            "unit": adm.unit_name,
            "source_label": fetched["source"],
            "external_api_calls": 1,
            "details": adm.trace,
        }

    return {
        "status": "UNIQUE_VERIFIED",
        "answer_text": fetched["answer"],
        "exact_value": adm.exact_str,
        "fp64_value": adm.fp64_value,
        "unit": adm.unit_name,
        "matched_node": adm.matched_node,
        "source_label": fetched["source"],
        "external_api_calls": 1,
        "details": {
            "handler": "OPEN_DATA_ROUTER_AUDITED",
            "source": fetched["source"],
            "topic": topic,
            "winning_node_id": (adm.matched_node or {}).get("node_id"),
            "winning_bucket_id": (adm.matched_node or {}).get("bucket_id"),
            "fact_auditor": "PASSED",
        },
    }
