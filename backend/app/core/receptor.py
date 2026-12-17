"""Step 1: Input Query Receptor (Dual-Path Splitter — Channel A vs 256-bit SimHash Channel B)."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from app.core.exact_si8 import ALIASES, ExactVal, id_to_unit_name, normalize_unit_name, unit_to_id
from app.core.l6_nl_parser import L6LightweightNLParser, L6ParsedSlots
from app.core.open_data_router import extract_clean_topic, is_ist_clock_query, is_weather_query


# Sorted longest-first unit regex tokens so "m/s2", "m/s", "usd/hr", "₹" match cleanly
_UNIT_ALT = "|".join(
    sorted((re.escape(k) for k in ALIASES if k), key=len, reverse=True)
)
# Matches numeric literals optionally followed by a physical/currency unit (never mid-token like H20 or CO2)
_QTY_RE = re.compile(
    rf"(?<![A-Za-z])(?P<cur_pre>[$₹])?\s*(?P<num>-?\d+(?:\.\d+)?)\s*(?P<unit>{_UNIT_ALT})?(?![A-Za-z0-9_])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ExtractedQuantity:
    raw: str
    exact: ExactVal
    fp64: float
    unit_name: str
    unit_id: int


@dataclass
class ReceptorOutput:
    raw_query: str
    mode: str
    intent: str
    quantities: list[ExtractedQuantity] = field(default_factory=list)
    operators: list[str] = field(default_factory=list)
    concept_terms: list[str] = field(default_factory=list)
    simhash_u64: list[int] = field(default_factory=list)
    sudoku_puzzle: str | None = None
    fact_assertion: dict[str, Any] | None = None
    l6_parsed: L6ParsedSlots | None = None
    tokens_used: int = 0

    def to_trace(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "intent": self.intent,
            "tokens_used_world_kb": self.tokens_used,
            "l6_nl_parser": {
                "language_style": self.l6_parsed.language_style if self.l6_parsed else "EN",
                "concept_hints": self.l6_parsed.matched_concept_hints if self.l6_parsed else [],
                "detected_formula": self.l6_parsed.detected_formula if self.l6_parsed else None,
                "canonical_query": self.l6_parsed.canonical_query if self.l6_parsed else self.raw_query,
            },
            "channel_a_bypass": [
                {
                    "exact": q.exact.format_exact(),
                    "fp64": q.fp64,
                    "unit": q.unit_name,
                    "si8_id": q.unit_id,
                }
                for q in self.quantities
            ],
            "operators": self.operators,
            "channel_b_simhash": {
                "terms": self.concept_terms,
                "signature_hex": " ".join(f"{w:016x}" for w in self.simhash_u64),
                "words_u64": [str(w) for w in self.simhash_u64],
            },
        }


_QUERY_STOPWORDS = frozenset({
    "what", "where", "who", "when", "why", "how", "is", "are", "was", "were",
    "the", "a", "an", "tell", "me", "find", "show", "give", "please", "whats",
    "kha", "kaha", "kahan", "kidhar", "kaun", "kon", "kab", "kaise",
    "hai", "hain", "kya", "ka", "ki", "ke", "ko", "se", "me", "mein", "batao", "bataiye",
})


def compute_whitened_simhash_256(text: str) -> tuple[np.ndarray, list[str]]:
    """
    Deterministic 256-bit whitened SimHash without an LLM tokenizer.
    Combines normalized concept words (with underscore decomposition) + character trigrams.
    """
    cleaned = re.sub(r"[^a-z0-9_]+", " ", text.lower()).strip()
    raw_words = [w for w in cleaned.split() if len(w) >= 2 and not w.isdigit() and w not in _QUERY_STOPWORDS]
    words: list[str] = []
    for w in raw_words:
        if w not in words:
            words.append(w)
        if "_" in w:
            for part in w.split("_"):
                if len(part) >= 2 and part not in _QUERY_STOPWORDS and part not in words:
                    words.append(part)

    features: list[tuple[str, float]] = []
    for w in words:
        sub_text = w.replace("_", " ")
        for tok in sub_text.split():
            if len(tok) >= 2:
                features.append((f"W:{tok}", 2.5))
                if len(tok) >= 3:
                    for i in range(len(tok) - 2):
                        features.append((f"T:{tok[i:i+3]}", 1.0))

    if not features:
        features = [("EMPTY", 1.0)]

    accum = np.zeros(256, dtype=np.float64)
    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=32).digest()
        bits = np.unpackbits(np.frombuffer(digest, dtype=np.uint8))
        # Balanced +/-1 projection acts as deterministic whitened hyperplane sign
        accum += np.where(bits == 1, weight, -weight)

    bit_vec = (accum >= 0.0).astype(np.uint8)
    packed = np.packbits(bit_vec).view(np.uint64).copy()
    return packed, words


def _extract_sudoku_81(text: str) -> str | None:
    compact = re.sub(r"[^0-9.]", "", text)
    if len(compact) == 81 and ("0" in compact or "." in compact):
        return compact.replace(".", "0")
    return None


def _parse_fact_assertion(text: str) -> dict[str, Any] | None:
    # Syntax examples:
    #   "fact: battery_cap = 18.0 WATT" or "save: car_speed = 45 m/s"
    m = re.match(
        r"^\s*(?:fact|save|assert|set)\s*:\s*([A-Za-z0-9_.\- ]+?)\s*=\s*(-?\d+(?:\.\d+)?)\s*([A-Za-z0-9_/$₹^]*)",
        text.strip(),
        re.IGNORECASE,
    )
    if not m:
        return None
    subj = m.group(1).strip().lower().replace(" ", "_")
    val_str = m.group(2)
    unit_raw = m.group(3).strip() or "DIMLESS"
    uname = normalize_unit_name(unit_raw)
    return {
        "subject": subj,
        "exact": ExactVal.from_str(val_str),
        "fp64": float(val_str),
        "unit": uname,
        "unit_id": unit_to_id(uname),
    }


def _detect_operators(text: str) -> list[str]:
    ops: list[str] = []
    lower = text.lower()
    if "+" in text or " add " in f" {lower} " or " plus " in f" {lower} ":
        ops.append("+")
    if re.search(r"(?<![A-Za-z0-9_])-(?![\d])", text) or " minus " in f" {lower} " or " subtract " in f" {lower} ":
        ops.append("-")
    if "*" in text or "×" in text or " times " in f" {lower} " or " multiply " in f" {lower} ":
        ops.append("*")
    if " / " in text or " divide " in f" {lower} " or " per " in f" {lower} ":
        if "/" in text or "divide" in lower:
            ops.append("/")
    for sym in ("<=", ">=", "<", ">", "="):
        if sym in text:
            ops.append(sym)
    return ops


class InputQueryReceptor:
    """Splits text or voice input via L6 Lightweight NL Parser into Channel-A exact registers and Channel-B 256-bit SimHash."""

    def __init__(self) -> None:
        self.l6 = L6LightweightNLParser()

    def split(self, query: str, mode: str = "text") -> ReceptorOutput:
        q_trim = query.strip()
        l6_slots = self.l6.parse(q_trim)
        sudoku = _extract_sudoku_81(q_trim)
        fact_cmd = _parse_fact_assertion(q_trim) or l6_slots.natural_save_fact

        parse_src = l6_slots.normalized_text if fact_cmd is None else q_trim
        quantities: list[ExtractedQuantity] = []
        for match in _QTY_RE.finditer(parse_src):
            cur_pre = match.group("cur_pre") or ""
            num_str = match.group("num")
            unit_str = (match.group("unit") or "").strip()
            if cur_pre and not unit_str:
                unit_str = cur_pre
            exact = ExactVal.from_str(num_str)
            uname = normalize_unit_name(unit_str) if unit_str else "DIMLESS"
            uid = unit_to_id(uname)
            quantities.append(
                ExtractedQuantity(
                    raw=match.group(0).strip(),
                    exact=exact,
                    fp64=exact.to_fp64(),
                    unit_name=id_to_unit_name(uid),
                    unit_id=uid,
                )
            )

        operators = _detect_operators(parse_src)
        if not operators and l6_slots.inferred_operator:
            operators = [l6_slots.inferred_operator]

        # Strip numbers & unit symbols before hashing concept terms + L6 synonym hints into Channel B
        topic_clean = extract_clean_topic(q_trim)
        concept_text = _QTY_RE.sub(" ", l6_slots.canonical_query or q_trim)
        simhash_vec, words = compute_whitened_simhash_256(f"{' '.join(l6_slots.matched_concept_hints)} {topic_clean} {concept_text}".strip())

        if sudoku is not None:
            intent = "SOLVE_SUDOKU"
        elif fact_cmd is not None:
            intent = "ASSERT_FACT"
        elif len(quantities) >= 2 and any(op in ("+", "-", "*", "/") for op in operators):
            intent = "VERIFY_EQUATION"
        elif is_ist_clock_query(q_trim):
            intent = "LIVE_IST_CLOCK"
        elif is_weather_query(q_trim):
            intent = "OPEN_METEO_WEATHER"
        else:
            intent = "QUERY_FACT"

        return ReceptorOutput(
            raw_query=q_trim,
            mode=mode,
            intent=intent,
            quantities=quantities,
            operators=operators,
            concept_terms=words,
            simhash_u64=[int(x) for x in simhash_vec],
            sudoku_puzzle=sudoku,
            fact_assertion=fact_cmd,
            l6_parsed=l6_slots,
            tokens_used=0,
        )
