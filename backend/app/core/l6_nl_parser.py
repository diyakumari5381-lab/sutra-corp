"""L6 Lightweight Bilingual (Hindi/Hinglish/English) NL Parser & Natural Answer Composer."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.core.exact_si8 import ExactVal, id_to_unit_name, normalize_unit_name, unit_to_id


# L6 concept synonym map -> canonical vault concept keys & search keywords
HINDI_ENGLISH_SYNONYMS: dict[str, tuple[str, ...]] = {
    "speed_of_light": ("prakash", "roshni", "light", "gati", "raftar", "c_vacuum", "speed_of_light"),
    "earth_gravity": ("prithvi", "dharti", "gravity", "gurutvakarshan", "gurutva", "earth_gravity"),
    "prana_thermal_wall_c": ("garmi", "tapman", "temperature", "skin", "thermal", "heat", "41c", "prana_thermal_wall_c"),
    "prana_power_ceiling_w": ("taqat", "power", "watt", "ceiling", "passive", "prana_power_ceiling_w"),
    "prana_mobile_ram_cap": ("mobile", "ram", "prana_mobile_ram_cap", "memory"),
    "battery_pack_energy_j": ("battery", "urja", "energy", "pack", "18wh", "battery_pack_energy_j"),
    "sutra_server_nodes": ("crore", "nodes", "server", "sutra_server_nodes", "10m"),
    "sutra_server_edges": ("edges", "rishte", "csr", "sutra_server_edges", "100m"),
    "hbm4_stack_power_w": ("hbm", "hbm4", "stack", "hbm4_stack_power_w"),
    "thermal_chassis_tc_s": ("cauer", "chassis", "time_constant", "thermal_chassis_tc_s"),
    "unit_price_gpu_node": ("kimat", "daam", "price", "gpu", "cost", "unit_price_gpu_node"),
    "invoice_total_usd": ("bill", "invoice", "total", "kharch", "invoice_total_usd"),
}

# Bilingual unit aliases mapped to canonical SI8 tokens
NL_UNIT_SYNONYMS: dict[str, str] = {
    "rupaye": "INR",
    "rupee": "INR",
    "rupees": "INR",
    "rs": "INR",
    "₹": "INR",
    "dollar": "USD",
    "dollars": "USD",
    "usd": "USD",
    "$": "USD",
    "kilo": "KG",
    "kilogram": "KG",
    "kilograms": "KG",
    "kg": "KG",
    "meter": "M",
    "meters": "M",
    "metre": "M",
    "m": "M",
    "second": "SEC",
    "seconds": "SEC",
    "sec": "SEC",
    "s": "SEC",
    "watt": "WATT",
    "watts": "WATT",
    "w": "WATT",
    "joule": "JOULE",
    "joules": "JOULE",
    "j": "JOULE",
    "volt": "VOLT",
    "volts": "VOLT",
    "v": "VOLT",
    "amp": "AMP",
    "amps": "AMP",
    "ampere": "AMP",
    "kelvin": "KELVIN",
    "celsius": "CELSIUS",
    "degc": "CELSIUS",
    "c": "CELSIUS",
    "hz": "HZ",
    "hertz": "HZ",
    "m/s": "M_PER_S",
    "mps": "M_PER_S",
    "m/s2": "M_PER_S2",
    "newton": "NEWTON",
    "n": "NEWTON",
}

HINDI_FILLERS = frozenset({
    "kya", "hai", "hain", "kha", "kaha", "kahan", "kidhar", "kaun", "kon", "kab", "kaise",
    "kitna", "kitni", "kitne", "batao", "bataye", "bataiye",
    "ka", "ki", "ke", "ko", "mein", "me", "par", "se", "aur", "and", "or",
    "what", "where", "who", "when", "why", "is", "are", "the", "a", "an", "tell", "me",
    "please", "how", "much", "many", "does", "do", "calculate", "compute", "find", "check", "verify",
    "agar", "if", "ho", "toh", "to", "karo", "nikaalo", "nikalo", "milega",
})


@dataclass
class L6ParsedSlots:
    raw_text: str
    normalized_text: str
    canonical_query: str
    matched_concept_hints: list[str] = field(default_factory=list)
    detected_formula: str | None = None
    natural_save_fact: dict[str, Any] | None = None
    inferred_operator: str | None = None
    language_style: str = "EN"  # EN | HI_HINGLISH
    is_greeting: bool = False
    greeting_reply: str | None = None


_GREETING_EXACT = {
    "hi", "hii", "hiii", "hello", "helo", "hey", "heyy", "namaste", "namaskar",
    "pranam", "ram ram", "salaam", "salam", "yo", "sup",
    "hi sutra", "hello sutra", "hey sutra", "namaste sutra", "namaste bhai", "hi bhai",
    "good morning", "good afternoon", "good evening", "good night",
    "shubh prabhat", "shubh sandhya",
    "kya haal hai", "kya haal", "kaise ho", "kaise hain", "aap kaise ho", "aap kaise hain",
    "how are you", "how r u", "thanks", "thank you", "thx", "dhanyawad", "shukriya",
}


class L6LightweightNLParser:
    """
    Zero-external-API L6 local natural-language parser & bilingual composer.
    Extracts structured concept hints, Hinglish/Hindi unit phrases, math operators,
    and formula declarations for deterministic verification in SUTRA-10M.
    """

    def parse(self, text: str) -> L6ParsedSlots:
        raw = text.strip()
        lower = raw.lower()
        clean_greet = re.sub(r"[^\w\s]", "", lower).strip()
        clean_greet = re.sub(r"\s+", " ", clean_greet)

        if clean_greet in _GREETING_EXACT or re.match(r"^(?:hi+|hello+|hey+|namaste+|namaskar)\b(?:\s+(?:sutra|ji|bhai|sir|boss|team))?$", clean_greet):
            if clean_greet in ("thanks", "thank you", "thx", "dhanyawad", "shukriya"):
                g_reply = (
                    "Dhanyawad! Main hamesha madad ke liye ready hoon. Koi bhi calculation, verified fact, "
                    "Sudoku puzzle, ya Camera/Video scan bhejiye!"
                )
            elif any(w in clean_greet for w in ("haal", "kaise", "how are", "how r u")):
                g_reply = (
                    "Main bilkul badhiya hoon, shukriya! Mera SUTRA-10M Zero-Token Engine, Memory Vault, "
                    "aur 24x7 Autonomous Workers sab HEALTHY chal rahe hain. Aaj main aapki kya madad karoon?"
                )
            else:
                g_reply = (
                    "Namaste! Main SUTRA-Corp hoon — aapka 100% offline Zero-Token Memory & Exact Math Assistant. "
                    "Aap mujhse Hindi/Hinglish ya English mein sawal pooch sakte hain (jaise 'prakash ki gati kitni hai?'), "
                    "yaad rakhne ke liye 'yaad rakho ...' bol sakte hain, ya Camera/Video scan chala sakte hain!"
                )
            return L6ParsedSlots(
                raw_text=raw,
                normalized_text=lower,
                canonical_query=clean_greet or "namaste",
                language_style="HI_HINGLISH",
                is_greeting=True,
                greeting_reply=g_reply,
            )

        # Detect Hinglish/Hindi style so final natural response speaks the user's language cleanly
        hi_markers = ("kya", "kha", "kaha", "kahan", "kidhar", "kitna", "kitni", "batao", "ka", "ki", "ke", "aur", "guna", "jodo", "ghatao", "bhaag", "yaad", "rakho", "gati", "taqat", "garmi", "rupaye")
        is_hi = any(re.search(rf"\b{m}\b", lower) for m in hi_markers) or ("₹" in raw)
        lang_style = "HI_HINGLISH" if is_hi else "EN"

        # 1. Detect natural Hindi/English "remember/save" assertions:
        # e.g. "yaad rakho mars_gravity 3.72 m/s2 hai" or "remember moon_gravity = 1.62 m/s2"
        save_fact = None
        m_nat = re.match(
            r"^\s*(?:yaad\s+rakho|save\s+karo|remember|note\s+that)\s+([a-z0-9_.\- ]+?)\s*(?:=|is|hai)?\s*(-?\d+(?:\.\d+)?)\s*([a-z0-9_/$₹^]*)",
            lower,
        )
        if m_nat and ":" not in raw:
            subj = m_nat.group(1).strip().replace(" ", "_")
            val_s = m_nat.group(2)
            u_raw = m_nat.group(3).strip() or "DIMLESS"
            u_mapped = NL_UNIT_SYNONYMS.get(u_raw, normalize_unit_name(u_raw))
            save_fact = {
                "subject": subj,
                "exact": ExactVal.from_str(val_s),
                "fp64": float(val_s),
                "unit": u_mapped,
                "unit_id": unit_to_id(u_mapped),
            }

        # 2. Detect natural Hindi/English math operator words and normalize to symbols
        norm = lower
        inferred_op = None
        if any(w in norm for w in (" guna ", " multiply ", " times ", " x ")):
            norm = re.sub(r"\b(?:guna|multiply|times)\b", " * ", norm)
            inferred_op = "*"
        elif any(w in norm for w in (" bhaag ", " divide ", " divided by ")):
            norm = re.sub(r"\b(?:divided\s+by|bhaag|divide)\b", " / ", norm)
            inferred_op = "/"
        elif any(w in norm for w in (" jodo ", " plus ", " add ", " sum ", " aur ")) and re.search(r"\d.*\d", norm):
            # Only convert "aur" to "+" when connecting numeric quantities
            norm = re.sub(r"\b(?:jodo|plus|add|sum)\b", " + ", norm)
            inferred_op = "+"
        elif any(w in norm for w in (" ghatao ", " minus ", " subtract ")):
            norm = re.sub(r"\b(?:ghatao|minus|subtract)\b", " - ", norm)
            inferred_op = "-"

        # Replace multilingual unit words cleanly so Channel-A regex picks up "₹" / "rupaye" / "kilo"
        for word_u, si_u in NL_UNIT_SYNONYMS.items():
            if word_u in ("$", "₹", "c", "m", "s", "w", "v", "j", "n"):
                continue
            norm = re.sub(rf"\b{re.escape(word_u)}\b", si_u, norm)

        # 3. Extract explicit formula or multi-quantity equation patterns for Auto-3D Lab trigger
        detected_formula = None
        m_form = re.search(r"(?:formula|equation|law)\s*[:=]\s*([^\n;]+)", raw, re.IGNORECASE)
        if m_form:
            detected_formula = m_form.group(1).strip()
        elif inferred_op in ("*", "/", "+", "-") and len(re.findall(r"-?\d+(?:\.\d+)?", norm)) >= 2:
            detected_formula = raw
        elif re.search(r"-?\d+(?:\.\d+)?\s*(?:[A-Za-z₹$/]+\s*)?[*+\-/]\s*-?\d+", norm):
            detected_formula = raw

        # 4. Concept synonym mapping (Hindi/Hinglish/English -> Vault canonical keys)
        tokens = set(re.findall(r"[a-z0-9_]+", lower))
        hints: list[str] = []
        best_hits: list[tuple[int, str]] = []
        for canon_key, kws in HINDI_ENGLISH_SYNONYMS.items():
            score = len(tokens & set(kws))
            if score > 0:
                best_hits.append((score, canon_key))
        best_hits.sort(reverse=True)
        for _, ck in best_hits[:3]:
            hints.append(ck)

        # Build clean canonical search string preserving numbers/operators + appending concept hints
        content_tokens = [t for t in re.findall(r"[a-z0-9_₹$]+", norm) if t not in HINDI_FILLERS]
        canon_str = " ".join(hints + content_tokens) if hints else " ".join(content_tokens)
        if not canon_str:
            canon_str = raw

        return L6ParsedSlots(
            raw_text=raw,
            normalized_text=norm,
            canonical_query=canon_str,
            matched_concept_hints=hints,
            detected_formula=detected_formula,
            natural_save_fact=save_fact,
            inferred_operator=inferred_op,
            language_style=lang_style,
        )

    def compose_natural_reply(
        self,
        parsed: L6ParsedSlots,
        status: str,
        exact_str: str | None,
        unit_name: str | None,
        matched_node: dict[str, Any] | None,
        neighbors: list[dict[str, Any]],
        trace_details: dict[str, Any],
    ) -> str:
        hi = parsed.language_style == "HI_HINGLISH"

        if status == "UNIQUE_VERIFIED":
            if matched_node:
                rel_str = ""
                if neighbors:
                    rel_str = " | Relations: " + ", ".join(
                        f"{n['relation']}->{n['target_key']}({n.get('value', '')} {n.get('unit', '')})"
                        for n in neighbors[:2]
                    )
                if hi:
                    return (
                        f"SUTRA-10M Proof Locked (`{matched_node['key']}`, Bucket #{matched_node['bucket_id']}): "
                        f"Iska exact verified maan **{exact_str} {unit_name}** hai (0 ULP, bina token guess ke). "
                        f"Source: {matched_node.get('summary', '')}{rel_str}"
                    )
                return (
                    f"Verified from Memory Vault (`{matched_node['key']}`, Bucket #{matched_node['bucket_id']}): "
                    f"**{exact_str} {unit_name}** (0-ULP Channel-A exact lock). "
                    f"{matched_node.get('summary', '')}{rel_str}"
                )
            if hi:
                return f"Channel-A Exact Math Verified (0 ULP): Sahi aur exact jawab **{exact_str} {unit_name}** hai."
            return f"Channel-A Verified (0 ULP Exact Arithmetic & SI8 Check): **{exact_str} {unit_name}**."

        if status == "FACT_COMMITTED":
            key = matched_node["key"] if matched_node else "fact"
            if hi:
                return f"Verified & Saved: `{key}` = **{exact_str} {unit_name}** ko SoA/CSR vault mein permanently save kar diya gaya hai (16B Undo Trail logged)."
            return f"Verified & Committed to persistent SoA/CSR vault: `{key}` = **{exact_str} {unit_name}** (16B Undo Trail logged)."

        if status == "SUDOKU_SOLVED":
            sdk = trace_details.get("sudoku", {})
            return (
                f"Sudoku Exact-Cover Solved (`uint64` bitsets, 0 matrix copies) in {sdk.get('latency_ms')} ms "
                f"| Pruned={sdk.get('pruned_bits')} bits | TrailPeak={sdk.get('trail_peak_bytes')} B | Row0={sdk.get('row_0')}"
            )

        if status in ("DIMENSIONAL_ERROR", "QUARANTINED_ISOLATED"):
            q = trace_details.get("quarantined_claim", {})
            reason = q.get("reason", "Unit or value conflict detected")
            if hi:
                return f"[{status}] Galat unit ya takrane wala data block kar diya gaya: {reason}. Vault ko 16B Undo Trail se surakshit rakha gaya."
            return f"[{status}] Blocked & quarantined via SI8 / Soft Conflict Isolation: {reason}. Vault state preserved."

        reason = trace_details.get("reason", "No verified proof inside Top-8 SimHash buckets.")
        if hi:
            return (
                f"UNKNOWN_BOUNDED: Is sawal ka pakka verified suboot abhi Memory Vault mein nahi hai ({reason}). "
                f"Main andaza nahi lagaunga — aap `fact: naam = value unit` ya Image/Video scan se ise sikha sakte hain."
            )
        return (
            f"UNKNOWN_BOUNDED: No verified evidence exists in the persistent Memory Vault ({reason}). "
            f"Refusing to guess — teach it via `fact: name = value unit` or Image/Video scan."
        )
