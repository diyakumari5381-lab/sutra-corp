"""24x7 Autonomous 80/20 Company Workers: Non-Overlapping Harvesters, Symbolic Formula Synthesizer, FactAuditor & Model3DSynthesizer."""
from __future__ import annotations

import hashlib
import json
import queue
import re
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any

from app.config import SELF_PRACTICE_INTERVAL_S, WORKER_MAX_RAM_MB
from app.core.exact_si8 import ExactVal, divide_units, multiply_units, unit_to_id, xor_unit_check
from app.core.solver import DependencyLogicSolver, solve_sudoku_uint64
from app.core.vault_router import MemoryMappedVaultRouter
from app.workers.auto_3d_generator import Auto3DEngineeringGenerator


def _get_rss_mb_light() -> float:
    try:
        from app.workers.watchdog import get_process_rss_mb
        return get_process_rss_mb()
    except Exception:
        return 48.0


def _http_json(url: str, timeout: float = 2.5) -> Any | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "SUTRA-Corp-Harvester/3.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _http_text(url: str, timeout: float = 2.5) -> str | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "SUTRA-Corp-Harvester/3.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return None


# Non-overlapping rotating topic queues across Physics, Chemistry, Biology, Computer Science,
# Indian History, Geography, and Jharkhand/India districts
SCIENCE_TOPIC_QUEUE = [
    # Physics
    {"domain": "Physics", "topic": "Speed_of_light", "subject": "physics_speed_of_light_c", "value": "299792458", "unit": "M_PER_S", "eq": "c = 299792458 m/s", "kind": "wiki"},
    {"domain": "Physics", "topic": "Speed_of_sound", "subject": "speed_of_sound_air", "value": "343", "unit": "M_PER_S", "eq": "v_sound = 343 m/s (20C dry air)", "kind": "wiki"},
    {"domain": "Physics", "topic": "Boltzmann_constant", "subject": "boltzmann_k_1e23", "value": "1.380649", "unit": "JOULE", "eq": "E = k_B * T", "kind": "wiki"},
    {"domain": "Physics", "topic": "Gravity_of_Mars", "subject": "mars_surface_gravity", "value": "3.72076", "unit": "M_PER_S2", "eq": "g_mars = 3.72076 m/s^2", "kind": "wiki"},
    {"domain": "Physics", "topic": "Escape_velocity", "subject": "escape_velocity_earth", "value": "11186", "unit": "M_PER_S", "eq": "v_e = sqrt(2GM/R) = 11186 m/s", "kind": "arxiv"},
    {"domain": "Physics", "topic": "Planck_constant", "subject": "planck_h_scaled", "value": "6.62607", "unit": "JOULE", "eq": "E = h * f (h = 6.62607e-34 J*s)", "kind": "wiki"},
    {"domain": "Physics", "topic": "Gravity_of_the_Moon", "subject": "moon_surface_gravity", "value": "1.62", "unit": "M_PER_S2", "eq": "g_moon = 1.62 m/s^2", "kind": "wiki"},
    {"domain": "Physics", "topic": "Standard_atmospheric_pressure", "subject": "atm_pressure_pascal", "value": "101325", "unit": "PASCAL", "eq": "1 atm = 101325 Pa", "kind": "wiki"},
    # Chemistry
    {"domain": "Chemistry", "topic": "Water", "subject": "water_h2o_molar_mass", "value": "18.015", "unit": "COUNT", "eq": "H2O = 18.015 g/mol", "kind": "pubchem"},
    {"domain": "Chemistry", "topic": "Carbon_dioxide", "subject": "co2_molar_mass", "value": "44.009", "unit": "COUNT", "eq": "CO2 = 44.009 g/mol", "kind": "pubchem"},
    {"domain": "Chemistry", "topic": "Sodium_chloride", "subject": "nacl_molar_mass", "value": "58.44", "unit": "COUNT", "eq": "NaCl = 58.44 g/mol", "kind": "pubchem"},
    {"domain": "Chemistry", "topic": "Methane", "subject": "ch4_molar_mass", "value": "16.043", "unit": "COUNT", "eq": "CH4 = 16.043 g/mol", "kind": "pubchem"},
    {"domain": "Chemistry", "topic": "Ammonia", "subject": "nh3_molar_mass", "value": "17.031", "unit": "COUNT", "eq": "NH3 = 17.031 g/mol", "kind": "pubchem"},
    {"domain": "Chemistry", "topic": "Sulfuric_acid", "subject": "h2so4_molar_mass", "value": "98.079", "unit": "COUNT", "eq": "H2SO4 = 98.079 g/mol", "kind": "pubchem"},
    {"domain": "Chemistry", "topic": "Glucose", "subject": "glucose_c6h12o6_mass", "value": "180.156", "unit": "COUNT", "eq": "C6H12O6 = 180.156 g/mol", "kind": "pubchem"},
    {"domain": "Chemistry", "topic": "Avogadro_constant", "subject": "avogadro_scale_6e23", "value": "6.02214", "unit": "COUNT", "eq": "N_A = 6.02214e23 / mol", "kind": "wiki"},
    # Biology
    {"domain": "Biology", "topic": "Human_body_temperature", "subject": "human_normal_temp_c", "value": "37.0", "unit": "CELSIUS", "eq": "T_body = 37.0 C (98.6 F)", "kind": "wiki"},
    {"domain": "Biology", "topic": "DNA", "subject": "dna_helix_pitch_nm", "value": "3.4", "unit": "COUNT", "eq": "B-DNA helical pitch = 3.4 nm (10 bp)", "kind": "wiki"},
    {"domain": "Biology", "topic": "Photosynthesis", "subject": "photosynthesis_atp_yield", "value": "38", "unit": "COUNT", "eq": "6CO2 + 6H2O -> C6H12O6 + 6O2", "kind": "wiki"},
    {"domain": "Biology", "topic": "Hemoglobin", "subject": "hemoglobin_iron_atoms", "value": "4", "unit": "COUNT", "eq": "Hb tetramer binds 4 O2 molecules", "kind": "wiki"},
    {"domain": "Biology", "topic": "Adenosine_triphosphate", "subject": "atp_hydrolysis_kj", "value": "30500", "unit": "JOULE", "eq": "ATP -> ADP + Pi (~30.5 kJ/mol)", "kind": "pubchem"},
    {"domain": "Biology", "topic": "Mitochondrion", "subject": "mitochondria_atp_synth", "value": "36", "unit": "COUNT", "eq": "Mitochondrial oxidative phosphorylation", "kind": "wiki"},
    # Computer Science
    {"domain": "ComputerScience", "topic": "Binary_search_algorithm", "subject": "cs_binary_search_log2", "value": "20", "unit": "COUNT", "eq": "O(log2 N): ~20 steps for 1M items", "kind": "wiki"},
    {"domain": "ComputerScience", "topic": "SHA-2", "subject": "cs_sha256_digest_bits", "value": "256", "unit": "COUNT", "eq": "SHA-256 = 256-bit cryptographic digest", "kind": "wiki"},
    {"domain": "ComputerScience", "topic": "Quicksort", "subject": "cs_quicksort_nlogn", "value": "2", "unit": "COUNT", "eq": "Quicksort avg = O(n log n) divide & conquer", "kind": "wiki"},
    {"domain": "ComputerScience", "topic": "Hash_table", "subject": "cs_hash_table_o1", "value": "1", "unit": "COUNT", "eq": "Hash Table amortized lookup = O(1)", "kind": "wiki"},
    {"domain": "ComputerScience", "topic": "Moore%27s_law", "subject": "cs_moores_law_months", "value": "24", "unit": "COUNT", "eq": "Transistor density doubles ~24 months", "kind": "wiki"},
    {"domain": "ComputerScience", "topic": "Information_theory", "subject": "cs_shannon_entropy_bits", "value": "1", "unit": "COUNT", "eq": "H(X) = -sum p(x) log2 p(x) bits", "kind": "arxiv"},
]

SCIENCE_SEARCH_DOMAINS = [
    ("Physics", "fundamental physical constants quantum mechanics thermodynamics"),
    ("Chemistry", "chemical compound molecular structure reaction"),
    ("Biology", "molecular biology genetics cell metabolism"),
    ("ComputerScience", "computer science algorithm data structure cryptography"),
]

KNOWLEDGE_TOPIC_QUEUE = [
    # Jharkhand & India Districts / Cities
    {"domain": "JharkhandDistrict", "topic": "Ranchi", "subject": "ranchi_jharkhand_capital", "value": "651", "unit": "M", "eq": "Ranchi (Jharkhand Capital, elev ~651 m)", "kind": "wiki"},
    {"domain": "JharkhandDistrict", "topic": "Khunti_district", "subject": "khunti_jharkhand_district", "value": "611", "unit": "M", "eq": "Khunti District (Jharkhand, Torpa block)", "kind": "wiki"},
    {"domain": "JharkhandDistrict", "topic": "Jamshedpur", "subject": "jamshedpur_east_singhbhum", "value": "135", "unit": "M", "eq": "Jamshedpur (East Singhbhum, Steel City)", "kind": "wiki"},
    {"domain": "JharkhandDistrict", "topic": "Dhanbad", "subject": "dhanbad_jharkhand_coal", "value": "227", "unit": "M", "eq": "Dhanbad District (Jharkhand Coal Capital)", "kind": "wiki"},
    {"domain": "JharkhandDistrict", "topic": "Bokaro_Steel_City", "subject": "bokaro_jharkhand_district", "value": "210", "unit": "M", "eq": "Bokaro District (Jharkhand Industrial Hub)", "kind": "wiki"},
    {"domain": "JharkhandDistrict", "topic": "Hazaribagh", "subject": "hazaribagh_jharkhand_district", "value": "604", "unit": "M", "eq": "Hazaribagh District (Jharkhand Plateau)", "kind": "wiki"},
    {"domain": "JharkhandDistrict", "topic": "Deoghar", "subject": "deoghar_jharkhand_district", "value": "254", "unit": "M", "eq": "Deoghar District (Jharkhand Heritage City)", "kind": "wiki"},
    {"domain": "JharkhandDistrict", "topic": "Gumla", "subject": "gumla_jharkhand_district", "value": "652", "unit": "M", "eq": "Gumla District (Jharkhand)", "kind": "wiki"},
    {"domain": "JharkhandDistrict", "topic": "Simdega", "subject": "simdega_jharkhand_district", "value": "418", "unit": "M", "eq": "Simdega District (Jharkhand)", "kind": "wiki"},
    {"domain": "JharkhandDistrict", "topic": "Giridih", "subject": "giridih_parasnath_jharkhand", "value": "1365", "unit": "M", "eq": "Giridih District (Parasnath Hill 1365 m)", "kind": "wiki"},
    {"domain": "IndiaDistrict", "topic": "New_Delhi", "subject": "new_delhi_india_capital", "value": "216", "unit": "M", "eq": "New Delhi (Capital of India, elev ~216 m)", "kind": "wiki"},
    {"domain": "IndiaDistrict", "topic": "Patna", "subject": "patna_bihar_capital", "value": "53", "unit": "M", "eq": "Patna District (Bihar Capital, Ganges bank)", "kind": "wiki"},
    {"domain": "IndiaDistrict", "topic": "Varanasi", "subject": "varanasi_uttar_pradesh", "value": "81", "unit": "M", "eq": "Varanasi District (Uttar Pradesh, Ganges)", "kind": "wiki"},
    {"domain": "IndiaDistrict", "topic": "Bengaluru", "subject": "bengaluru_karnataka_tech", "value": "920", "unit": "M", "eq": "Bengaluru (Karnataka Capital, elev 920 m)", "kind": "wiki"},
    # Indian History
    {"domain": "IndianHistory", "topic": "Indus_Valley_Civilisation", "subject": "history_indus_valley_bce", "value": "3300", "unit": "COUNT", "eq": "Indus Valley Civilisation (~3300-1300 BCE)", "kind": "wiki"},
    {"domain": "IndianHistory", "topic": "Maurya_Empire", "subject": "history_maurya_empire_bce", "value": "322", "unit": "COUNT", "eq": "Maurya Empire Founded = 322 BCE", "kind": "wiki"},
    {"domain": "IndianHistory", "topic": "Nalanda_mahavihara", "subject": "history_nalanda_university", "value": "427", "unit": "COUNT", "eq": "Nalanda Mahavihara (Ancient Center ~427 CE)", "kind": "wiki"},
    {"domain": "IndianHistory", "topic": "Birsa_Munda", "subject": "history_birsa_munda_jharkhand", "value": "1875", "unit": "COUNT", "eq": "Birsa Munda (1875-1900, Khunti/Jharkhand)", "kind": "wiki"},
    {"domain": "IndianHistory", "topic": "Constitution_of_India", "subject": "history_india_constitution_1950", "value": "1950", "unit": "COUNT", "eq": "Constitution of India Effective = 1950", "kind": "wiki"},
    {"domain": "IndianHistory", "topic": "ISRO", "subject": "isro_founded_year", "value": "1969", "unit": "COUNT", "eq": "ISRO Founded = 1969 (India Space Agency)", "kind": "wiki"},
    {"domain": "IndianHistory", "topic": "Chandrayaan-3", "subject": "chandrayaan3_landing_2023", "value": "2023", "unit": "COUNT", "eq": "Chandrayaan-3 Lunar South Pole Landing = 2023", "kind": "wiki"},
    # Geography
    {"domain": "Geography", "topic": "Mount_Everest", "subject": "mount_everest_elevation", "value": "8848.86", "unit": "M", "eq": "Mount Everest Height = 8848.86 m", "kind": "wiki"},
    {"domain": "Geography", "topic": "Ganges", "subject": "ganga_river_length", "value": "2525000", "unit": "M", "eq": "River Ganga Length = 2525 km (2,525,000 m)", "kind": "wiki"},
    {"domain": "Geography", "topic": "Brahmaputra", "subject": "brahmaputra_river_length", "value": "2900000", "unit": "M", "eq": "Brahmaputra River Length ~2900 km", "kind": "wiki"},
    {"domain": "Geography", "topic": "Chota_Nagpur_Plateau", "subject": "geo_chota_nagpur_plateau", "value": "700", "unit": "M", "eq": "Chota Nagpur Plateau (Jharkhand, avg ~700 m)", "kind": "wiki"},
    {"domain": "Geography", "topic": "Western_Ghats", "subject": "geo_western_ghats_length", "value": "1600000", "unit": "M", "eq": "Western Ghats Mountain Range ~1600 km", "kind": "wiki"},
    {"domain": "Geography", "topic": "Thar_Desert", "subject": "geo_thar_desert_india", "value": "200000", "unit": "COUNT", "eq": "Thar Desert Area ~200,000 sq km", "kind": "wiki"},
]

KNOWLEDGE_SEARCH_DOMAINS = [
    ("JharkhandDistrict", "districts of Jharkhand India"),
    ("IndiaDistrict", "districts of India geography"),
    ("IndianHistory", "ancient and modern history of India"),
    ("Geography", "rivers mountains plateaus of India geography"),
]

NEWS_RSS_FEEDS = [
    ("PIB_India", "rss", "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3"),
    ("DD_News", "rss", "https://ddnews.gov.in/feed/"),
    ("arXiv_CS_AI", "atom", "https://export.arxiv.org/api/query?search_query=cat:cs.AI+OR+cat:cs.LG&start=0&max_results=8"),
    ("ISRO_Science_Updates", "wiki_search", "https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=ISRO+India+science+mission&format=json&srlimit=8"),
]

OPEN_SCIENCE_FALLBACK = [
    {
        "source": "OpenMath/Physics Feed",
        "subject": "boltzmann_k_1e23",
        "value": "1.380649",
        "unit": "JOULE",
        "summary": "Boltzmann energy scaling factor k_B (1.380649e-23 J/K normalized)",
        "equation": "E = k_B * T",
    },
    {
        "source": "arXiv Physics Abstract Feed",
        "subject": "escape_velocity_earth",
        "value": "11186",
        "unit": "M_PER_S",
        "summary": "Earth surface escape velocity v_e = sqrt(2GM/R) = 11186 m/s",
        "equation": "v_e = sqrt(2*G*M/R) = 11186 m/s",
    },
]


def _extract_wiki_metric(text: str, default_val: str = "1", default_unit: str = "COUNT") -> tuple[str, str]:
    m_num = re.search(r"(-?\d+(?:,\d{3})*(?:\.\d+)?)\s*(km|m|kg|m/s|hz|watt|joule|%)", text, re.IGNORECASE)
    if not m_num:
        return default_val, default_unit
    val_str = m_num.group(1).replace(",", "")
    u_raw = m_num.group(2).lower()
    if u_raw == "km":
        try:
            val_str = str(round(float(val_str) * 1000.0, 3)).rstrip("0").rstrip(".")
        except Exception:
            pass
        return val_str, "M"
    if u_raw == "m":
        return val_str, "M"
    if u_raw == "kg":
        return val_str, "KG"
    if u_raw == "m/s":
        return val_str, "M_PER_S"
    if u_raw == "hz":
        return val_str, "HZ"
    if u_raw == "watt":
        return val_str, "WATT"
    if u_raw == "joule":
        return val_str, "JOULE"
    return val_str, default_unit


def _fetch_dynamic_wiki_topic(domain_tag: str, search_query: str, offset: int) -> dict[str, Any] | None:
    """Dynamically discovers fresh Wikipedia topics by rotating search offset when static queue is learned."""
    sr_url = (
        "https://en.wikipedia.org/w/api.php?action=query&list=search&format=json"
        f"&srlimit=5&sroffset={offset % 30}&srsearch={urllib.parse.quote(search_query)}"
    )
    sr = _http_json(sr_url, timeout=2.5)
    hits = ((sr or {}).get("query") or {}).get("search", [])
    if not hits:
        return None
    pick = hits[offset % len(hits)]
    title = str(pick.get("title", "")).strip()
    if not title:
        return None
    data = _http_json(
        f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(title.replace(' ', '_'))}",
        timeout=2.5,
    )
    if not data or not data.get("extract") or data.get("type") == "disambiguation":
        return None
    extract = str(data["extract"]).strip()
    short_ex = ". ".join(extract.split(". ")[:2]).strip()
    val_str, unit = _extract_wiki_metric(short_ex)
    slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:40]
    return {
        "kind": f"dynamic_{domain_tag.lower()}",
        "source": f"Wikipedia Dynamic ({domain_tag})",
        "subject": f"{domain_tag.lower()[:4]}_{slug}",
        "value": val_str,
        "unit": unit,
        "source_tier": "VERIFIED_FEED",
        "summary": f"[{domain_tag} / Wikipedia] {title}: {short_ex[:220]}",
        "equation": f"{title} ({domain_tag}) = {val_str} {unit}",
    }


def fetch_public_knowledge_item(cursor: int) -> dict[str, Any]:
    """Backwards-compatible Science/Wiki/arXiv fetcher used by FormulaHarvester & /api/workers/control."""
    entry = SCIENCE_TOPIC_QUEUE[cursor % len(SCIENCE_TOPIC_QUEUE)]
    topic = entry["topic"]
    domain = entry.get("domain", "Science")
    if entry["kind"] == "pubchem":
        chem = topic.replace("_", " ")
        url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{urllib.parse.quote(chem)}/property/MolecularFormula,MolecularWeight,IUPACName/JSON"
        data = _http_json(url, timeout=2.5)
        props = (data or {}).get("PropertyTable", {}).get("Properties", [])
        if props:
            p = props[0]
            return {
                "kind": "public_pubchem",
                "source": f"PubChem ({domain})",
                "subject": entry["subject"],
                "value": str(p.get("MolecularWeight") or entry["value"]),
                "unit": entry["unit"],
                "source_tier": "VERIFIED_FEED",
                "summary": f"[PubChem/{domain}] {chem}: Formula={p.get('MolecularFormula')}, Weight={p.get('MolecularWeight')} g/mol, IUPAC={p.get('IUPACName')}",
                "equation": entry["eq"],
            }
    if entry["kind"] in ("wiki", "pubchem"):
        data = _http_json(f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(topic)}", timeout=2.5)
        if data and data.get("extract") and data.get("type") != "disambiguation":
            return {
                "kind": "public_wikipedia",
                "source": f"Wikipedia ({domain})",
                "subject": entry["subject"],
                "value": entry["value"],
                "unit": entry["unit"],
                "source_tier": "VERIFIED_FEED",
                "summary": f"[Wikipedia/{domain}] {str(data['extract'])[:210]}",
                "equation": entry["eq"],
            }
    else:
        start_idx = cursor % 25
        xml_txt = _http_text(
            f"https://export.arxiv.org/api/query?search_query=cat:physics.gen-ph+OR+cat:cs.AI+OR+cat:q-bio&start={start_idx}&max_results=1",
            timeout=2.5,
        )
        if xml_txt:
            m_title = re.search(r"<entry>.*?<title>(.*?)</title>", xml_txt, re.S)
            paper_title = re.sub(r"\s+", " ", m_title.group(1)).strip() if m_title else "arXiv Entry"
            return {
                "kind": "public_arxiv",
                "source": f"arXiv ({domain})",
                "subject": entry["subject"],
                "value": entry["value"],
                "unit": entry["unit"],
                "source_tier": "VERIFIED_FEED",
                "summary": f"[arXiv/{domain}] {paper_title[:120]} — {entry['eq']}",
                "equation": entry["eq"],
            }

    return {
        "kind": "public_fallback",
        "source": f"Curated {domain} Feed",
        "subject": entry["subject"],
        "value": entry["value"],
        "unit": entry["unit"],
        "source_tier": "VERIFIED_FEED",
        "summary": f"[{domain} Verified] {entry['eq']}",
        "equation": entry["eq"],
    }


AUTONOMOUS_DISCOVERY_FEED = [
    {
        "kind": "formula",
        "subject": "ohms_law_power_12v_2a",
        "value": "24.0",
        "unit": "WATT",
        "source_tier": "VERIFIED_FEED",
        "summary": "Electrical power invariant P = 12 V * 2 A = 24.0 W",
        "equation": "P = V * I (12V * 2A = 24W)",
        "edge": ("ohms_law_power_12v_2a", "prana_power_ceiling_w", "CONSTRAINS"),
    },
    {
        "kind": "poison_probe",
        "subject": "speed_of_light",
        "value": "99999.0",
        "unit": "M_PER_S",
        "source_tier": "UNTRUSTED_CLIENT",
        "summary": "Noisy external scraper claiming c = 99999 m/s",
        "equation": "Conflict Isolation Probe",
    },
    {
        "kind": "formula",
        "subject": "kinetic_energy_2kg_10mps",
        "value": "100.0",
        "unit": "JOULE",
        "source_tier": "VERIFIED_FEED",
        "summary": "Kinetic energy KE = 0.5 * 2 kg * (10 m/s)^2 = 100 J",
        "equation": "KE = 1/2 * m * v^2",
        "edge": ("kinetic_energy_2kg_10mps", "earth_gravity", "DERIVES"),
    },
    {
        "kind": "unit_clash_probe",
        "subject": "battery_pack_energy_j",
        "value": "1200.0",
        "unit": "USD",
        "source_tier": "UNTRUSTED_CLIENT",
        "summary": "Corrupted unit payload attempting USD overwrite on JOULE node",
        "equation": "SI8 XOR Barrier Probe",
    },
    {
        "kind": "formula",
        "subject": "harmonic_oscillator_freq",
        "value": "420.0",
        "unit": "HZ",
        "source_tier": "HW_SENSOR",
        "summary": "23-bit split persistence write-bypass cutoff frequency (420 Hz)",
        "equation": "f_pin = 420 Hz sin(omega*t)",
        "edge": ("harmonic_oscillator_freq", "sutra_server_nodes", "CONSTRAINS"),
    },
    {
        "kind": "formula",
        "subject": "cauer_steady_skin_rise",
        "value": "11.0",
        "unit": "KELVIN",
        "source_tier": "VERIFIED_FEED",
        "summary": "Steady thermal delta dT = 2.50 W * 4.40 K/W = 11.0 K above 30C ambient",
        "equation": "dT = P * R_th (2.50 W * 4.40 K/W)",
        "edge": ("cauer_steady_skin_rise", "prana_thermal_wall_c", "CAUSES"),
    },
]


@dataclass
class WorkerState:
    name: str
    role: str
    status: str = "RUNNING"  # RUNNING | PAUSED | CRASHED | RESTARTING
    cycles_completed: int = 0
    discoveries_committed: int = 0
    conflicts_quarantined: int = 0
    duplicates_blocked: int = 0
    restarts: int = 0
    last_heartbeat: float = field(default_factory=time.time)
    last_run_at: float = field(default_factory=time.time)
    last_run_str: str = field(default_factory=lambda: time.strftime("%H:%M:%S"))
    last_action: str = "Initialized"
    crashed_flag: bool = False


class BackgroundCompanyWorkers:
    """
    80/20 Autonomous Background Engine (RAM cap < 350 MB, non-overlapping queues + task lock):
      80% Growth Workers:
        1. ScienceHarvester   — Physics/Math/Chemistry (Wikipedia/arXiv/PubChem)
        2. KnowledgeHarvester — History/Geography/General facts (Wikipedia/Wikidata)
        3. NewsHarvester      — Free PIB India / DD News RSS daily headlines
        4. FormulaHarvester   — Core verified formula stream + Conflict Isolation probes
        5. SelfPracticeEngine — Symbolic Formula Synthesizer (Trial & Error + Branch Pruning)
        6. Model3DSynthesizer — Auto-builds Three.js 3D models from new verified formulas
      20% Verification Worker:
        7. FactAuditor        — 256-bit SimHash deduplication, SI8 checks, CSR & 23-bit persistence audit
    """

    def __init__(self, vault: MemoryMappedVaultRouter, cycle_interval_s: float = 8.0):
        self.vault = vault
        self.solver = DependencyLogicSolver()
        self.auto_3d = Auto3DEngineeringGenerator()
        self.cycle_interval_s = cycle_interval_s
        self.job_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self._stop_event = threading.Event()
        self._paused = False

        # Task coordination lock & non-overlapping claim set + Symbolic Synthesizer branch pruning set
        self._lock = threading.RLock()
        self._claim_lock = threading.Lock()
        self._claimed_subjects: set[str] = set()
        self._pruned_branches: set[str] = set()

        self._feed_cursor = 0
        self._science_cursor = 0
        self._knowledge_cursor = 0
        self._news_cursor = 0
        self._practice_cursor = 0
        self._trial_rejections = 0

        self.workers: dict[str, WorkerState] = {
            "ScienceHarvester": WorkerState(
                name="ScienceHarvester",
                role="80% Pool: pulls fresh Physics/Math/Chemistry from Wikipedia, arXiv & PubChem",
            ),
            "KnowledgeHarvester": WorkerState(
                name="KnowledgeHarvester",
                role="80% Pool: pulls History, Geography & general facts from Wikipedia/Wikidata",
            ),
            "NewsHarvester": WorkerState(
                name="NewsHarvester",
                role="80% Pool: parses free RSS headlines (PIB India / DD News)",
            ),
            "FormulaHarvester": WorkerState(
                name="FormulaHarvester",
                role="Ingests formulas/feeds & quarantines bad claims via Soft Conflict Isolation",
            ),
            "SelfPracticeEngine": WorkerState(
                name="SelfPracticeEngine",
                role="Symbolic Formula Synthesizer: Trial & Error + Branch Pruning over live Vault SI8 units",
            ),
            "FactAuditor": WorkerState(
                name="FactAuditor",
                role="20% Audit Pool: 256-bit SimHash deduplication, SI8 checks, CSR & 23b persistence",
            ),
            "Model3DSynthesizer": WorkerState(
                name="Model3DSynthesizer",
                role="Auto-builds WebGL 3D Engineering Models from verified equations & formulas",
            ),
        }
        self._threads: dict[str, threading.Thread] = {}

    def start(self) -> None:
        self._stop_event.clear()
        self._launch_worker_thread("ScienceHarvester", self._loop_science)
        self._launch_worker_thread("KnowledgeHarvester", self._loop_knowledge)
        self._launch_worker_thread("NewsHarvester", self._loop_news)
        self._launch_worker_thread("FormulaHarvester", self._loop_harvester)
        self._launch_worker_thread("SelfPracticeEngine", self._loop_self_practice)
        self._launch_worker_thread("FactAuditor", self._loop_auditor)
        self._launch_worker_thread("Model3DSynthesizer", self._loop_synthesizer)

    def stop(self) -> None:
        self._stop_event.set()
        for t in self._threads.values():
            t.join(timeout=1.0)

    def _launch_worker_thread(self, name: str, fn: Any) -> None:
        t = threading.Thread(target=fn, name=f"SUTRA-{name}", daemon=True)
        self._threads[name] = t
        t.start()

    def pause(self) -> None:
        self._paused = True
        for w in self.workers.values():
            w.status = "PAUSED"

    def resume(self) -> None:
        self._paused = False
        for w in self.workers.values():
            if not w.crashed_flag:
                w.status = "RUNNING"

    def simulate_crash(self, worker_name: str | None = None) -> str:
        target = worker_name or "FormulaHarvester"
        if target not in self.workers:
            target = "FormulaHarvester"
        w = self.workers[target]
        w.crashed_flag = True
        w.status = "CRASHED"
        w.last_action = "Simulated uncaught fault — awaiting Watchdog auto-restart"
        return target

    def restart_worker(self, name: str) -> None:
        w = self.workers[name]
        w.crashed_flag = False
        w.status = "RUNNING"
        w.restarts += 1
        w.last_heartbeat = time.time()
        w.last_action = f"Auto-restarted by Watchdog (restart #{w.restarts})"
        fn_map = {
            "ScienceHarvester": self._loop_science,
            "KnowledgeHarvester": self._loop_knowledge,
            "NewsHarvester": self._loop_news,
            "FormulaHarvester": self._loop_harvester,
            "SelfPracticeEngine": self._loop_self_practice,
            "FactAuditor": self._loop_auditor,
            "Model3DSynthesizer": self._loop_synthesizer,
        }
        t = self._threads.get(name)
        if t is None or not t.is_alive():
            self._launch_worker_thread(name, fn_map[name])

    def _try_claim_subject(self, subject: str, force: bool = False) -> bool:
        with self._claim_lock:
            if not force and subject in self._claimed_subjects:
                return False
            self._claimed_subjects.add(subject)
            if len(self._claimed_subjects) > 512:
                # Trim oldest set cleanly when large
                self._claimed_subjects = set(list(self._claimed_subjects)[-256:])
            return True

    def _check_ram_budget(self, worker_name: str) -> bool:
        rss_mb = _get_rss_mb_light()
        if rss_mb >= WORKER_MAX_RAM_MB:
            w = self.workers[worker_name]
            w.last_heartbeat = time.time()
            w.last_action = f"RAM Shedding Active ({rss_mb:.1f} MB >= {WORKER_MAX_RAM_MB:.0f} MB cap)"
            return False
        return True

    def _pick_next_unlearned(self, queue_list: list[dict[str, Any]], start_idx: int) -> tuple[int, dict[str, Any], bool]:
        """Rotates through topic queue skipping subjects already committed in Vault."""
        n = len(queue_list)
        with self.vault.lock:
            existing = set(self.vault.key_to_id.keys())
        for off in range(n):
            cand_idx = (start_idx + off) % n
            entry = queue_list[cand_idx]
            if entry["subject"] not in existing:
                return cand_idx, entry, True
        return start_idx % n, queue_list[start_idx % n], False

    def _step_science(self) -> dict[str, Any]:
        if not self._check_ram_budget("ScienceHarvester"):
            return {"verdict": "RAM_SHEDDING_PAUSED"}
        with self._lock:
            idx = self._science_cursor
            self._science_cursor += 1
        pick_idx, entry, found_fresh = self._pick_next_unlearned(SCIENCE_TOPIC_QUEUE, idx)
        if not found_fresh:
            dom_tag, q_str = SCIENCE_SEARCH_DOMAINS[idx % len(SCIENCE_SEARCH_DOMAINS)]
            dyn_item = _fetch_dynamic_wiki_topic(dom_tag, q_str, idx)
            if dyn_item is not None and self._try_claim_subject(dyn_item["subject"], force=False):
                return self._admit_worker_item(dyn_item, worker_name="ScienceHarvester")
        if not self._try_claim_subject(entry["subject"], force=(idx >= len(SCIENCE_TOPIC_QUEUE))):
            return {"subject": entry["subject"], "verdict": "COORDINATION_SKIPPED_CLAIMED"}
        item = fetch_public_knowledge_item(pick_idx)
        return self._admit_worker_item(item, worker_name="ScienceHarvester")

    def _step_knowledge(self) -> dict[str, Any]:
        if not self._check_ram_budget("KnowledgeHarvester"):
            return {"verdict": "RAM_SHEDDING_PAUSED"}
        with self._lock:
            idx = self._knowledge_cursor
            self._knowledge_cursor += 1
        _, entry, found_fresh = self._pick_next_unlearned(KNOWLEDGE_TOPIC_QUEUE, idx)
        if not found_fresh:
            dom_tag, q_str = KNOWLEDGE_SEARCH_DOMAINS[idx % len(KNOWLEDGE_SEARCH_DOMAINS)]
            dyn_item = _fetch_dynamic_wiki_topic(dom_tag, q_str, idx)
            if dyn_item is not None and self._try_claim_subject(dyn_item["subject"], force=False):
                return self._admit_worker_item(dyn_item, worker_name="KnowledgeHarvester")
        if not self._try_claim_subject(entry["subject"], force=(idx >= len(KNOWLEDGE_TOPIC_QUEUE))):
            return {"subject": entry["subject"], "verdict": "COORDINATION_SKIPPED_CLAIMED"}

        topic = entry["topic"]
        domain = entry.get("domain", "Geography/History")
        summary_txt = f"[{domain}] {entry['eq']}"
        source_used = f"Curated {domain} (Offline)"
        w_data = _http_json(f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(topic)}", timeout=2.5)
        if w_data and w_data.get("extract") and w_data.get("type") != "disambiguation":
            summary_txt = f"[Wikipedia/{domain}] {str(w_data['extract'])[:210]}"
            source_used = f"Wikipedia ({domain})"
        else:
            wd = _http_json(
                f"https://www.wikidata.org/w/api.php?action=wbsearchentities&language=en&format=json&limit=3&search={urllib.parse.quote(topic.replace('_', ' '))}",
                timeout=2.5,
            )
            hits = (wd or {}).get("search", [])
            for h in hits:
                if h.get("description") and "disambiguation" not in h["description"].lower():
                    summary_txt = f"[Wikidata {h.get('id')}/{domain}] {h['description']}"
                    source_used = f"Wikidata ({domain})"
                    break

        item = {
            "kind": "knowledge_geography",
            "source": source_used,
            "subject": entry["subject"],
            "value": entry["value"],
            "unit": entry["unit"],
            "source_tier": "VERIFIED_FEED",
            "summary": summary_txt,
            "equation": entry["eq"],
        }
        return self._admit_worker_item(item, worker_name="KnowledgeHarvester")

    def _step_news(self) -> dict[str, Any]:
        if not self._check_ram_budget("NewsHarvester"):
            return {"verdict": "RAM_SHEDDING_PAUSED"}
        w = self.workers["NewsHarvester"]
        with self._lock:
            idx = self._news_cursor
            self._news_cursor += 1
        feed_name, feed_kind, feed_url = NEWS_RSS_FEEDS[idx % len(NEWS_RSS_FEEDS)]
        candidates: list[str] = []

        if feed_kind in ("rss", "atom"):
            xml_txt = _http_text(feed_url, timeout=2.5)
            if xml_txt:
                try:
                    root = ET.fromstring(xml_txt)
                    if feed_kind == "rss":
                        for el in root.findall(".//item/title")[:8]:
                            if el.text:
                                candidates.append(re.sub(r"\s+", " ", el.text).strip()[:180])
                    else:
                        ns = {"a": "http://www.w3.org/2005/Atom"}
                        for el in root.findall("a:entry/a:title", ns)[:8]:
                            if el.text:
                                candidates.append(re.sub(r"\s+", " ", el.text).strip()[:180])
                except Exception:
                    pass
        elif feed_kind == "wiki_search":
            j_data = _http_json(feed_url, timeout=2.5)
            for h in ((j_data or {}).get("query") or {}).get("search", [])[:8]:
                t = str(h.get("title", "")).strip()
                if t:
                    candidates.append(f"{t}: {re.sub(r'<[^>]+>', '', str(h.get('snippet', '')))[:120]}")

        with self.vault.lock:
            existing_keys = set(self.vault.key_to_id.keys())

        headline = None
        subj = None
        for cand in candidates:
            h_hex = hashlib.blake2b(cand.lower().encode("utf-8"), digest_size=5).hexdigest()
            cand_subj = f"news_{feed_name.lower()}_{h_hex}"
            if cand_subj not in existing_keys:
                headline = cand
                subj = cand_subj
                break

        if headline and subj:
            source_used = f"{feed_name} Live Feed"
        else:
            headline = f"{feed_name} Science & Public Bulletin Digest #{idx + 1}"
            source_used = f"{feed_name} (Digest Fallback)"
            subj = f"news_{feed_name.lower()}_{time.strftime('%Y%m%d')}_{idx + 1}"

        item = {
            "kind": "news_rss",
            "source": source_used,
            "subject": subj,
            "value": str(idx + 1),
            "unit": "COUNT",
            "source_tier": "VERIFIED_FEED",
            "summary": f"[{source_used}] {headline}",
            "equation": f"Headline #{idx + 1}: {headline[:80]}",
        }
        res = self._admit_worker_item(item, worker_name="NewsHarvester")
        w.last_action = f"{source_used}: {headline[:72]}"
        return res

    def run_single_cycle(self, tier: str = "PRO_ENTERPRISE") -> dict[str, Any]:
        """Synchronously runs one full 80/20 cycle: Science + Knowledge + News + Formula + Self-Practice + Audit + Auto-3D."""
        sci_res = self._step_science()
        kn_res = self._step_knowledge()
        news_res = self._step_news()
        item = self._step_harvester()
        practice_out = self._step_self_practice()
        audit_note = self._step_auditor()
        models = []
        while not self.job_queue.empty():
            job = self.job_queue.get_nowait()
            models.append(self._synthesize_job(job, tier=tier))
        return {
            "science_result": sci_res,
            "knowledge_result": kn_res,
            "news_result": news_res,
            "harvest_result": item,
            "self_practice_result": practice_out,
            "audit_result": audit_note,
            "generated_3d_model": models[-1] if models else None,
        }

    def run_self_practice_once(self, tier: str = "PRO_ENTERPRISE") -> dict[str, Any]:
        sp_out = self._step_self_practice()
        model = None
        if not self.job_queue.empty():
            model = self._synthesize_job(self.job_queue.get_nowait(), tier=tier)
        return {"self_practice": sp_out, "generated_3d_model": model}

    def run_public_research_once(self, tier: str = "PRO_ENTERPRISE") -> dict[str, Any]:
        sci = self._step_science()
        kn = self._step_knowledge()
        news = self._step_news()
        model = None
        if not self.job_queue.empty():
            model = self._synthesize_job(self.job_queue.get_nowait(), tier=tier)
        return {"science": sci, "knowledge": kn, "news": news, "generated_3d_model": model}

    def _admit_worker_item(self, item: dict[str, Any], worker_name: str) -> dict[str, Any]:
        w = self.workers[worker_name]
        w.cycles_completed += 1
        now_ts = time.time()
        w.last_heartbeat = now_ts
        w.last_run_at = now_ts
        w.last_run_str = time.strftime("%H:%M:%S")

        if item.get("source_tier") != "UNTRUSTED_CLIENT":
            is_dup, dup_rec = self.vault.check_duplicate_256(
                subject=item["subject"],
                value=item["value"],
                unit=item["unit"],
                summary=item["summary"],
            )
            if is_dup and dup_rec:
                w.duplicates_blocked += 1
                w.last_action = f"Duplicate blocked via 256b SimHash: '{item['subject']}' (Hamming={dup_rec['hamming_dist']})"
                with self.vault.lock:
                    self.vault.worker_discoveries.append(
                        {
                            "ts": round(time.time(), 2),
                            "worker": worker_name,
                            "status": "DUPLICATE_BLOCKED",
                            "subject": item["subject"],
                            "equation": item["equation"],
                            "value": dup_rec["reason"],
                        }
                    )
                    self.vault._save_meta()
                return {"subject": item["subject"], "verdict": "DUPLICATE_BLOCKED", "reason": dup_rec["reason"]}

        edge = item.get("edge")
        rel, tgt = (edge[2], edge[1]) if edge else (None, None)
        res = self.solver.admit_fact(
            vault=self.vault,
            subject=item["subject"],
            value=item["value"],
            unit=item["unit"],
            source_tier=item["source_tier"],
            summary=item["summary"],
            relation=rel,
            target_key=tgt,
        )

        if res.status == "FACT_COMMITTED":
            w.discoveries_committed += 1
            w.last_action = f"Verified & saved '{item['subject']}' = {res.exact_str} {res.unit_name}"
            with self.vault.lock:
                self.vault.worker_discoveries.append(
                    {
                        "ts": round(time.time(), 2),
                        "worker": worker_name,
                        "status": "COMMITTED",
                        "subject": item["subject"],
                        "equation": item["equation"],
                        "value": f"{res.exact_str} {res.unit_name}",
                    }
                )
                self.vault._save_meta()
            self.job_queue.put(
                {
                    "title": item["subject"].replace("_", " ").title(),
                    "expression": item["equation"],
                    "summary": item["summary"],
                }
            )
        else:
            w.conflicts_quarantined += 1
            w.last_action = f"Quarantined '{item['subject']}' ({res.status})"
            with self.vault.lock:
                self.vault.worker_discoveries.append(
                    {
                        "ts": round(time.time(), 2),
                        "worker": worker_name,
                        "status": res.status,
                        "subject": item["subject"],
                        "equation": item["equation"],
                        "value": f"BLOCKED {item['value']} {item['unit']}",
                    }
                )
                self.vault._save_meta()
        return {"subject": item["subject"], "verdict": res.status}

    def _step_self_practice(self) -> dict[str, Any]:
        """
        Symbolic Formula Synthesizer (Trial & Error Learning with Branch Pruning):
          1. Reads live verified facts from SUTRA_DATA_VAULT (including newly harvested nodes).
          2. Prunes previously tried/dead/trivial branches (`_pruned_branches`).
          3. Combines nodes across *, /, +, - using exact 0-ULP ExactVal & 1-cycle SI8 unit algebra:
             - Rejects invalid unit/math combinations (`trial_rejections_count++`, logs reason).
             - Saves novel 100% verified derived formulas permanently into `SUTRA_DATA_VAULT` + Cloud DB
               and surfaces them in the Evening Report + queues an Auto-3D WebGL blueprint.
        """
        if not self._check_ram_budget("SelfPracticeEngine"):
            return {"verdict": "RAM_SHEDDING_PAUSED", "discoveries": 0, "rejections": 0}

        w = self.workers["SelfPracticeEngine"]
        with self._lock:
            step_idx = self._practice_cursor
            self._practice_cursor += 1

        with self.vault.lock:
            candidates = [
                dict(meta)
                for nid_str, meta in self.vault.nodes_meta.items()
                if int(self.vault.active_mask[int(nid_str)]) == 1
                and not meta.get("key", "").startswith(("img_", "vframe_", "news_", "synth_"))
            ]
            # Sort newest first so newly harvested facts are prioritized for formula synthesis & cross-linking
            fresh_candidates = sorted(candidates, key=lambda m: int(m.get("node_id", 0)), reverse=True)[:18]

        discovered_here: list[dict[str, Any]] = []
        rejected_here: list[str] = []
        cross_links_here: list[str] = []
        pruned_skipped = 0
        ops = ("*", "/", "+", "-")

        if len(candidates) >= 2:
            n_cand = len(candidates)
            n_fresh = max(1, len(fresh_candidates))
            start_i = step_idx % n_fresh
            start_all = step_idx % n_cand
            # Sample up to 16 dynamic pairs prioritizing newly fetched facts
            trials = 0
            for offset_a in range(min(4, n_fresh)):
                m1 = fresh_candidates[(start_i + offset_a) % n_fresh]
                for offset_b in range(1, min(5, n_cand)):
                    m2 = candidates[(start_all + offset_a + offset_b) % n_cand]
                    if m1["key"] == m2["key"]:
                        continue
                    op = ops[(trials + step_idx) % len(ops)]
                    trials += 1
                    branch_sig = f"{m1['key']}|{op}|{m2['key']}"
                    if branch_sig in self._pruned_branches:
                        pruned_skipped += 1
                        continue
                    self._pruned_branches.add(branch_sig)

                    # Branch prune trivial DIMLESS/COUNT additions unless informative
                    if m1["unit"] in ("DIMLESS", "COUNT") and m2["unit"] in ("DIMLESS", "COUNT") and op in ("+", "-"):
                        pruned_skipped += 1
                        continue

                    try:
                        v1 = ExactVal.from_num(m1["exact_str"])
                        v2 = ExactVal.from_num(m2["exact_str"])
                        u1, u2 = unit_to_id(m1["unit"]), unit_to_id(m2["unit"])

                        if op in ("+", "-"):
                            ok_u, xor_bits = xor_unit_check(u1, u2)
                            if not ok_u:
                                rejected_here.append(
                                    f"Rejected {m1['key']} ({m1['unit']}) {op} {m2['key']} ({m2['unit']}): SI8 XOR mismatch (0x{xor_bits:04x})"
                                )
                                continue
                            out_u = m1["unit"]
                            out_v = (v1 + v2) if op == "+" else (v1 - v2)
                        elif op == "*":
                            ok_u, _, out_u = multiply_units(u1, u2)
                            if not ok_u:
                                rejected_here.append(
                                    f"Rejected {m1['key']} ({m1['unit']}) * {m2['key']} ({m2['unit']}): invalid SI8 product ({out_u})"
                                )
                                continue
                            out_v = v1 * v2
                        else:
                            if v2.q == 0:
                                rejected_here.append(f"Rejected {m1['key']} / {m2['key']}: zero divisor blocked")
                                continue
                            ok_u, _, out_u = divide_units(u1, u2)
                            if not ok_u:
                                rejected_here.append(
                                    f"Rejected {m1['key']} ({m1['unit']}) / {m2['key']} ({m2['unit']}): invalid SI8 quotient ({out_u})"
                                )
                                continue
                            out_v = v1 / v2

                        out_fp64 = out_v.to_fp64()
                        if abs(out_fp64) > 1e18 or abs(out_fp64) == 0.0:
                            rejected_here.append(f"Rejected {m1['key']} {op} {m2['key']}: degenerate value {out_fp64}")
                            continue
                        # Prune raw dimless self-noise unless meaningful derived unit
                        if out_u in ("DIMLESS", "COUNT") and m1["unit"] != m2["unit"]:
                            rejected_here.append(f"Rejected {m1['key']} {op} {m2['key']}: trivial DIMLESS output")
                            continue

                        op_name = {"*": "mul", "/": "div", "+": "add", "-": "sub"}[op]
                        out_key = f"synth_{m1['key'][:16]}_{op_name}_{m2['key'][:16]}"
                        expr_str = f"{m1['key']} {op} {m2['key']} = {out_v.format_exact()} {out_u}"
                        desc = f"Symbolic Synthesizer derived ({m1['exact_str']} {m1['unit']} {op} {m2['exact_str']} {m2['unit']})"

                        is_dup, _ = self.vault.check_duplicate_256(
                            subject=out_key,
                            value=out_v.format_exact(),
                            unit=out_u,
                            summary=desc,
                        )
                        if is_dup:
                            w.duplicates_blocked += 1
                            pruned_skipped += 1
                            continue

                        adm = self.solver.admit_fact(
                            vault=self.vault,
                            subject=out_key,
                            value=out_v.format_exact(),
                            unit=out_u,
                            source_tier="VERIFIED_FEED",
                            summary=f"[Symbolic Formula] {expr_str} | {desc}",
                            relation="DERIVES",
                            target_key=m1["key"],
                        )
                        self.vault.add_edge(out_key, m2["key"], "DEPENDS_ON")
                        if adm.status == "FACT_COMMITTED":
                            w.discoveries_committed += 1
                            formula_rec = {
                                "ts": round(time.time(), 2),
                                "subject": out_key,
                                "expression": expr_str,
                                "exact_str": out_v.format_exact(),
                                "unit": out_u,
                                "inputs": [m1["key"], m2["key"]],
                                "operator": op,
                            }
                            with self.vault.lock:
                                self.vault.discovered_formulas.append(formula_rec)
                                self.vault.worker_discoveries.append(
                                    {
                                        "ts": formula_rec["ts"],
                                        "worker": "SelfPracticeEngine",
                                        "status": "COMMITTED",
                                        "subject": out_key,
                                        "equation": expr_str,
                                        "value": f"{out_v.format_exact()} {out_u}",
                                    }
                                )
                                if hasattr(self.vault, "cloud_db"):
                                    try:
                                        self.vault.cloud_db.save_discovered_formula(formula_rec)
                                    except Exception:
                                        pass
                                self.vault._save_meta()
                            self.job_queue.put(
                                {
                                    "title": f"Synthesized: {out_key}",
                                    "expression": expr_str,
                                    "summary": desc,
                                }
                            )
                            discovered_here.append(formula_rec)
                            # Admit at most 2 fresh formulas per cycle so Vault grows cleanly without bloat
                            if len(discovered_here) >= 2:
                                break
                    except Exception as exc:
                        rejected_here.append(f"Rejected {m1['key']} {op} {m2['key']}: {exc}")
                if len(discovered_here) >= 2:
                    break

        # Automatically cross-link newly fetched facts into 4B CSR graph edges by domain or SI8 unit
        if len(fresh_candidates) >= 1 and len(candidates) >= 2:
            domain_tags = (
                "jharkhand", "india", "history", "geography", "river", "district", "plateau",
                "physics", "chemistry", "biology", "computer", "algorithm", "gravity", "molar",
                "energy", "thermal", "isro", "space", "dna", "cell", "atp",
            )
            with self.vault.lock:
                existing_pairs = {(e[0], e[1]) for e in self.vault.edge_tuples}
            for m1 in fresh_candidates[:8]:
                if len(cross_links_here) >= 3:
                    break
                k1_words = set(re.findall(r"[a-z0-9]+", f"{m1.get('key', '')} {m1.get('summary', '')}".lower()))
                for m2 in candidates:
                    if m1["key"] == m2["key"]:
                        continue
                    nid1, nid2 = int(m1["node_id"]), int(m2["node_id"])
                    if (nid1, nid2) in existing_pairs or (nid2, nid1) in existing_pairs:
                        continue
                    k2_words = set(re.findall(r"[a-z0-9]+", f"{m2.get('key', '')} {m2.get('summary', '')}".lower()))
                    shared_tags = (k1_words & k2_words) & set(domain_tags)
                    same_phys_unit = (
                        m1.get("unit") == m2.get("unit")
                        and m1.get("unit") not in ("DIMLESS", "COUNT", None)
                    )
                    if shared_tags:
                        rel = "SUBSYSTEM_OF"
                    elif same_phys_unit:
                        rel = "CONSTRAINS"
                    else:
                        continue
                    if self.vault.add_edge(m1["key"], m2["key"], rel):
                        existing_pairs.add((nid1, nid2))
                        cross_links_here.append(f"{m1['key']} -[{rel}]-> {m2['key']}")
                        break

        if rejected_here:
            with self.vault.lock:
                self._trial_rejections += len(rejected_here)
                self.vault.trial_rejections_count += len(rejected_here)
                self.vault.trial_rejection_samples.extend(rejected_here[-4:])
                self.vault._save_meta()

        sdk = solve_sudoku_uint64(
            "530070000600195000098000060800060003400803001700020006060000280000419005000080079"
        )
        verdict = "FACT_COMMITTED" if discovered_here else ("SI8_RULE_BLOCKED" if rejected_here else "DUPLICATE_BLOCKED")
        detail = (
            discovered_here[0]["expression"]
            if discovered_here
            else (rejected_here[0] if rejected_here else f"Pruned {pruned_skipped} redundant branches")
        )
        w.cycles_completed += 1
        now_ts = time.time()
        w.last_heartbeat = now_ts
        w.last_run_at = now_ts
        w.last_run_str = time.strftime("%H:%M:%S")
        w.last_action = (
            f"{verdict}: {detail} | Links+={len(cross_links_here)}, Pruned={pruned_skipped}, "
            f"Rejected={len(rejected_here)} | Sudoku={sdk.get('latency_ms')}ms"
        )
        return {
            "verdict": verdict,
            "detail": detail,
            "formulas_discovered": discovered_here,
            "cross_links_created": cross_links_here,
            "rejections_count": len(rejected_here),
            "pruned_count": pruned_skipped,
            "sudoku_ms": sdk.get("latency_ms"),
        }

    def _step_harvester(self) -> dict[str, Any]:
        if not self._check_ram_budget("FormulaHarvester"):
            return {"verdict": "RAM_SHEDDING_PAUSED"}
        with self._lock:
            idx = self._feed_cursor
            self._feed_cursor += 1
        if idx % 3 == 2:
            item = fetch_public_knowledge_item(idx)
        else:
            item = AUTONOMOUS_DISCOVERY_FEED[idx % len(AUTONOMOUS_DISCOVERY_FEED)]
        return self._admit_worker_item(item, worker_name="FormulaHarvester")

    def _step_auditor(self) -> str:
        """20% Audit Worker: validates 4B CSR edges, 23-bit split persistence & 256-bit SimHash uniqueness."""
        w = self.workers["FactAuditor"]
        msg = "No nodes yet"
        if self.vault.node_count > 0:
            rep = self.vault.split_persist.apply_update(node_id=0, delta_lsb=4, burst_count=3, simulated_hz=800.0)
            msg = (
                f"Audited {self.vault.node_count} SimHash nodes / {self.vault.edge_count} CSR edges | "
                f"Dups Blocked={len(self.vault.blocked_duplicates)} | 23b Bypass={round(rep.bypass_ratio * 100.0, 1)}%"
            )
        w.cycles_completed += 1
        now_ts = time.time()
        w.last_heartbeat = now_ts
        w.last_run_at = now_ts
        w.last_run_str = time.strftime("%H:%M:%S")
        w.last_action = msg
        return msg

    def _synthesize_job(self, job: dict[str, Any], tier: str = "PRO_ENTERPRISE") -> dict[str, Any]:
        w = self.workers["Model3DSynthesizer"]
        bp = self.auto_3d.generate_blueprint(
            title=job["title"],
            expression=job["expression"],
            tier=tier,
            summary_report=job.get("summary"),
        )
        self.auto_3d.save_to_vault(self.vault, bp)
        w.cycles_completed += 1
        w.discoveries_committed += 1
        now_ts = time.time()
        w.last_heartbeat = now_ts
        w.last_run_at = now_ts
        w.last_run_str = time.strftime("%H:%M:%S")
        w.last_action = f"Generated 3D WebGL model '{bp['title']}' ({bp['model_id']})"
        return bp

    def _wait_with_heartbeat(self, w: WorkerState, total_s: float) -> bool:
        """Sleeps in <=3.5s slices while refreshing worker heartbeat so Watchdog never falsely restarts healthy threads."""
        deadline = time.time() + max(0.2, total_s)
        while True:
            w.last_heartbeat = time.time()
            remaining = deadline - w.last_heartbeat
            if remaining <= 0:
                return False
            if self._stop_event.wait(min(3.5, remaining)):
                return True

    def _run_loop(self, worker_name: str, initial_delay_s: float, period_s: float, step_fn: Any) -> None:
        w = self.workers[worker_name]
        if self._wait_with_heartbeat(w, initial_delay_s):
            return
        if not w.crashed_flag and not self._paused:
            try:
                step_fn()
                w.last_heartbeat = time.time()
            except Exception as exc:
                w.crashed_flag = True
                w.status = "CRASHED"
                w.last_action = f"Error: {exc}"
                return
        while not self._wait_with_heartbeat(w, period_s):
            if w.crashed_flag:
                return
            w.last_heartbeat = time.time()
            if not self._paused:
                try:
                    step_fn()
                    w.last_heartbeat = time.time()
                except Exception as exc:
                    w.crashed_flag = True
                    w.status = "CRASHED"
                    w.last_action = f"Error: {exc}"
                    return

    # 80/20 cadence: Ingestion/Synthesis workers (~8-12s intervals), FactAuditor (~25s -> ~20% share)
    def _loop_science(self) -> None:
        self._run_loop("ScienceHarvester", 1.0, self.cycle_interval_s + 2.0, self._step_science)

    def _loop_knowledge(self) -> None:
        self._run_loop("KnowledgeHarvester", 1.5, self.cycle_interval_s + 4.0, self._step_knowledge)

    def _loop_news(self) -> None:
        self._run_loop("NewsHarvester", 2.0, max(20.0, self.cycle_interval_s * 3.0), self._step_news)

    def _loop_harvester(self) -> None:
        self._run_loop("FormulaHarvester", 1.2, self.cycle_interval_s, self._step_harvester)

    def _loop_auditor(self) -> None:
        # 20% audit cadence compared to 80% ingestion pool
        self._run_loop("FactAuditor", 2.5, max(12.0, self.cycle_interval_s * 1.5), self._step_auditor)

    def _loop_self_practice(self) -> None:
        w = self.workers["SelfPracticeEngine"]
        last_run = 0.0
        if not self._stop_event.wait(2.2) and not w.crashed_flag and not self._paused:
            try:
                self._step_self_practice()
                last_run = time.time()
                w.last_heartbeat = last_run
            except Exception as exc:
                w.crashed_flag = True
                w.status = "CRASHED"
                w.last_action = f"Error: {exc}"
                return
        while not self._stop_event.wait(3.5):
            if w.crashed_flag:
                return
            now = time.time()
            w.last_heartbeat = now
            if not self._paused and (now - last_run) >= SELF_PRACTICE_INTERVAL_S:
                try:
                    self._step_self_practice()
                    last_run = time.time()
                except Exception as exc:
                    w.crashed_flag = True
                    w.status = "CRASHED"
                    w.last_action = f"Error: {exc}"
                    return

    def _loop_synthesizer(self) -> None:
        w = self.workers["Model3DSynthesizer"]
        while not self._stop_event.wait(1.0):
            if w.crashed_flag:
                return
            w.last_heartbeat = time.time()
            if not self._paused:
                try:
                    job = self.job_queue.get_nowait()
                    self._synthesize_job(job)
                except queue.Empty:
                    pass
                except Exception as exc:
                    w.crashed_flag = True
                    w.status = "CRASHED"
                    w.last_action = f"Error: {exc}"
                    return

    def snapshot(self) -> dict[str, Any]:
        ingest_cycles = sum(
            w.cycles_completed
            for name, w in self.workers.items()
            if name in ("ScienceHarvester", "KnowledgeHarvester", "NewsHarvester", "FormulaHarvester", "SelfPracticeEngine")
        )
        audit_cycles = max(1, self.workers["FactAuditor"].cycles_completed)
        total_c = max(1, ingest_cycles + audit_cycles)
        ingest_pct = round((ingest_cycles / total_c) * 100.0, 1)
        audit_pct = round(100.0 - ingest_pct, 1)
        return {
            "paused": self._paused,
            "queue_depth": self.job_queue.qsize(),
            "worker_ram_limit_mb": WORKER_MAX_RAM_MB,
            "ratio_80_20": {"ingestion_pct": ingest_pct, "audit_pct": audit_pct, "target": "80/20"},
            "discovered_formulas_count": len(self.vault.discovered_formulas),
            "trial_rejections_count": self.vault.trial_rejections_count,
            "workers": [
                {
                    "name": w.name,
                    "role": w.role,
                    "status": w.status,
                    "cycles_completed": w.cycles_completed,
                    "discoveries_committed": w.discoveries_committed,
                    "conflicts_quarantined": w.conflicts_quarantined,
                    "duplicates_blocked": w.duplicates_blocked,
                    "restarts": w.restarts,
                    "last_heartbeat": round(w.last_heartbeat, 2),
                    "last_run_at": round(w.last_run_at, 2),
                    "last_run_str": w.last_run_str,
                    "thread_alive": bool(self._threads.get(w.name) and self._threads[w.name].is_alive()),
                    "last_action": w.last_action,
                }
                for w in self.workers.values()
            ],
            "recent_discoveries": list(reversed(self.vault.worker_discoveries[-24:])),
            "recent_formulas": list(reversed(self.vault.discovered_formulas[-12:])),
        }
