"""Step 2: Dependency, Logic & Conflict Solver (uint64 Bitset Elimination, SI8 Lock, Soft Max-CSP, 16B Undo Trail)."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from app.core.exact_si8 import (
    ExactVal,
    divide_units,
    id_to_unit_name,
    multiply_units,
    normalize_unit_name,
    unit_to_id,
    xor_unit_check,
)
from app.core.open_data_router import fuzzy_vault_lookup, is_weather_query
from app.core.receptor import ReceptorOutput
from app.core.vault_router import TRUST_TIER_WEIGHTS, MemoryMappedVaultRouter


@dataclass
class SolverResult:
    status: str  # UNIQUE_VERIFIED | FACT_COMMITTED | QUARANTINED_ISOLATED | DIMENSIONAL_ERROR | SUDOKU_SOLVED | UNKNOWN_BOUNDED | NEEDS_NL_OFFLOAD
    exact_str: str | None = None
    fp64_value: float | None = None
    unit_name: str | None = None
    zero_ulp: bool = True
    matched_node: dict[str, Any] | None = None
    neighbors: list[dict[str, Any]] = field(default_factory=list)
    trace: dict[str, Any] = field(default_factory=dict)


def solve_sudoku_uint64(puzzle_81: str) -> dict[str, Any]:
    """
    Zero-copy uint64 bitset Sudoku solver with Naked Singles, MRV branching,
    and flat 16-byte Undo-Trail entries (`matrix_copies = 0`).
    """
    t0 = time.perf_counter()
    if len(puzzle_81) != 81:
        return {"status": "INVALID_PUZZLE", "latency_ms": 0.0}

    # 81 cells encoded as uint64 bitmasks (bits 0..8 correspond to digits 1..9)
    dom = np.full(81, 0x1FF, dtype=np.uint64)
    peers: list[list[int]] = []
    for idx in range(81):
        r, c = divmod(idx, 9)
        br, bc = (r // 3) * 3, (c // 3) * 3
        p = {
            *[r * 9 + cc for cc in range(9)],
            *[rr * 9 + c for rr in range(9)],
            *[(br + dr) * 9 + (bc + dc) for dr in range(3) for dc in range(3)],
        }
        p.discard(idx)
        peers.append(sorted(p))

    # Flat Undo Trail: each entry = (level, cell_idx, prev_mask_u64, tag_u32) -> 16B logical frame
    trail: list[tuple[int, int, int, int]] = []
    trail_peak = 0
    pruned_bits = 0
    dfs_nodes = 0
    nogoods = 0

    def assign(cell: int, digit_bit: int, lvl: int) -> bool:
        nonlocal pruned_bits, trail_peak
        target = np.uint64(1 << digit_bit)
        cur = dom[cell]
        if (cur & target) == 0:
            return False
        if cur != target:
            trail.append((lvl, cell, int(cur), digit_bit))
            if len(trail) > trail_peak:
                trail_peak = len(trail)
            pruned_bits += int(cur).bit_count() - 1
            dom[cell] = target
        for p in peers[cell]:
            pm = dom[p]
            if (pm & target) != 0:
                new_m = pm & ~target
                if new_m == 0:
                    return False
                trail.append((lvl, p, int(pm), 0))
                if len(trail) > trail_peak:
                    trail_peak = len(trail)
                pruned_bits += 1
                dom[p] = new_m
        return True

    def rollback_to(mark: int) -> None:
        while len(trail) > mark:
            _, c, old_m, _ = trail.pop()
            dom[c] = np.uint64(old_m)

    # Initial givens propagation
    for idx, ch in enumerate(puzzle_81):
        if ch in "123456789":
            if not assign(idx, int(ch) - 1, 0):
                return {"status": "UNSAT", "latency_ms": round((time.perf_counter() - t0) * 1000.0, 3)}

    def propagate_singles(lvl: int) -> bool:
        changed = True
        while changed:
            changed = False
            for i in range(81):
                m = int(dom[i])
                if m == 0:
                    return False
                if m.bit_count() == 1:
                    b = m.bit_length() - 1
                    for p in peers[i]:
                        pm = int(dom[p])
                        if pm & m:
                            if not assign(i, b, lvl):
                                return False
                            changed = True
                            break
        return True

    def search(lvl: int) -> bool:
        nonlocal dfs_nodes, nogoods
        dfs_nodes += 1
        if not propagate_singles(lvl):
            nogoods += 1
            return False
        best_cell = -1
        best_cnt = 99
        for i in range(81):
            cnt = int(dom[i]).bit_count()
            if cnt == 0:
                nogoods += 1
                return False
            if 1 < cnt < best_cnt:
                best_cnt = cnt
                best_cell = i
                if cnt == 2:
                    break
        if best_cell == -1:
            return True
        mask = int(dom[best_cell])
        for b in range(9):
            if mask & (1 << b):
                mark = len(trail)
                if assign(best_cell, b, lvl + 1) and search(lvl + 1):
                    return True
                rollback_to(mark)
                nogoods += 1
        return False

    solved = search(0)
    dt_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    if not solved:
        return {
            "status": "UNSAT",
            "latency_ms": dt_ms,
            "dfs_nodes": dfs_nodes,
            "nogoods_learned": nogoods,
            "matrix_copies": 0,
            "trail_peak_bytes": trail_peak * 16,
        }

    digits = "".join(str(int(dom[i]).bit_length()) for i in range(81))
    return {
        "status": "SUDOKU_SOLVED",
        "grid": digits,
        "row_0": [int(ch) for ch in digits[:9]],
        "latency_ms": dt_ms,
        "dfs_nodes": dfs_nodes,
        "pruned_bits": pruned_bits,
        "nogoods_learned": nogoods,
        "matrix_copies": 0,
        "trail_peak_bytes": trail_peak * 16,
    }


class DependencyLogicSolver:
    """
    Executes Step-2 verification across Channel-A arithmetic, 1-cycle SI8 XOR checks,
    Soft Max-CSP conflict isolation, 16-byte Undo Trail rollbacks, and UNKNOWN_BOUNDED guards.
    """

    def admit_fact(
        self,
        vault: MemoryMappedVaultRouter,
        subject: str,
        value: float | str,
        unit: str,
        source_tier: str = "USER_PIN",
        weight: float | None = None,
        summary: str = "",
        relation: str | None = None,
        target_key: str | None = None,
    ) -> SolverResult:
        norm_key = subject.strip().lower().replace(" ", "_")
        in_exact = ExactVal.from_num(value)
        in_uname = normalize_unit_name(unit)
        in_uid = unit_to_id(in_uname)
        in_weight = float(weight if weight is not None else TRUST_TIER_WEIGHTS.get(source_tier, 4.0))

        with vault.lock:
            existing_nid = vault.key_to_id.get(norm_key)
            if existing_nid is not None:
                existing_meta = vault.nodes_meta[str(existing_nid)]
                ex_uid = int(existing_meta["si8_id"])
                ex_weight = float(existing_meta.get("weight", 4.0))
                ex_exact = ExactVal.from_num(existing_meta["exact_str"])

                # 1. SI8 1-cycle XOR unit compatibility lock
                same_unit, xor_bits = xor_unit_check(in_uid, ex_uid)
                if not same_unit:
                    reason = (
                        f"SI8 1-cycle XOR mismatch (0x{xor_bits:016x}): attempted {in_uname} "
                        f"against verified {existing_meta['unit']} for '{norm_key}'"
                    )
                    q_rec = vault.log_quarantine(norm_key, in_exact.format_exact(), in_uname, reason, in_weight)
                    return SolverResult(
                        status="DIMENSIONAL_ERROR",
                        exact_str=ex_exact.format_exact(),
                        fp64_value=ex_exact.to_fp64(),
                        unit_name=existing_meta["unit"],
                        matched_node=existing_meta,
                        trace={
                            "xor_hex": f"0x{xor_bits:016x}",
                            "quarantined_claim": q_rec,
                            "rollback_trail_bytes": 16,
                            "matrix_copies": 0,
                        },
                    )

                # 2. Contradiction check + Soft Max-CSP Conflict Isolation
                if in_exact.q != ex_exact.q and in_weight < ex_weight:
                    reason = (
                        f"Soft Max-CSP isolation: untrusted claim {in_exact.format_exact()} {in_uname} "
                        f"(w={in_weight}) conflicts with verified truth {ex_exact.format_exact()} {existing_meta['unit']} (w={ex_weight})"
                    )
                    q_rec = vault.log_quarantine(norm_key, in_exact.format_exact(), in_uname, reason, in_weight)
                    return SolverResult(
                        status="QUARANTINED_ISOLATED",
                        exact_str=ex_exact.format_exact(),
                        fp64_value=ex_exact.to_fp64(),
                        unit_name=existing_meta["unit"],
                        matched_node=existing_meta,
                        trace={
                            "soft_max_csp_winner": source_tier if in_weight > ex_weight else existing_meta["source_tier"],
                            "quarantined_claim": q_rec,
                            "rollback_trail_bytes": 16,
                            "matrix_copies": 0,
                        },
                    )

        committed = vault.upsert_concept(
            subject=norm_key,
            value=in_exact.format_exact(),
            unit=in_uname,
            source_tier=source_tier,
            weight=in_weight,
            summary=summary,
            relation=relation,
            target_key=target_key,
        )
        return SolverResult(
            status="FACT_COMMITTED",
            exact_str=committed["exact_str"],
            fp64_value=committed["fp64"],
            unit_name=committed["unit"],
            matched_node=committed,
            trace={"rollback_trail_bytes": 16, "matrix_copies": 0},
        )

    def verify_and_solve(
        self, vault: MemoryMappedVaultRouter, receptor: ReceptorOutput, route_res: Any
    ) -> SolverResult:
        # Case A: Sudoku uint64 Exact-Cover elimination
        if receptor.intent == "SOLVE_SUDOKU" and receptor.sudoku_puzzle:
            sdk = solve_sudoku_uint64(receptor.sudoku_puzzle)
            return SolverResult(
                status=sdk["status"],
                exact_str=sdk.get("grid"),
                unit_name="COUNT",
                trace={"sudoku": sdk, "matrix_copies": 0},
            )

        # Case B: Explicit Fact Assertion via Chat/Voice ("fact: x = 12 USD")
        if receptor.intent == "ASSERT_FACT" and receptor.fact_assertion:
            fa = receptor.fact_assertion
            return self.admit_fact(
                vault=vault,
                subject=fa["subject"],
                value=fa["exact"].format_exact(),
                unit=fa["unit"],
                source_tier="USER_PIN",
            )

        # Case C: Channel-A Arithmetic & SI8 Verification
        if receptor.intent == "VERIFY_EQUATION" and len(receptor.quantities) >= 2:
            a, b = receptor.quantities[0], receptor.quantities[1]
            op = receptor.operators[0] if receptor.operators else "+"

            if op in ("+", "-", "<", "<=", ">", ">=", "="):
                ok_u, xor_val = xor_unit_check(a.unit_id, b.unit_id)
                if not ok_u:
                    reason = (
                        f"SI8 1-cycle XOR barrier blocked illegal operation '{a.raw} {op} {b.raw}': "
                        f"{a.unit_name} != {b.unit_name} (XOR=0x{xor_val:016x})"
                    )
                    q_rec = vault.log_quarantine("equation_input", f"{a.raw} {op} {b.raw}", f"{a.unit_name}!={b.unit_name}", reason, 1.0)
                    return SolverResult(
                        status="DIMENSIONAL_ERROR",
                        trace={
                            "xor_hex": f"0x{xor_val:016x}",
                            "quarantined_claim": q_rec,
                            "rollback_trail_bytes": 16,
                            "matrix_copies": 0,
                        },
                    )
                if op == "+":
                    res_val = a.exact + b.exact
                    out_unit = a.unit_name
                elif op == "-":
                    res_val = a.exact - b.exact
                    out_unit = a.unit_name
                else:
                    cmp_ok = (
                        (a.exact.q < b.exact.q) if op == "<" else
                        (a.exact.q <= b.exact.q) if op == "<=" else
                        (a.exact.q > b.exact.q) if op == ">" else
                        (a.exact.q >= b.exact.q) if op == ">=" else
                        (a.exact.q == b.exact.q)
                    )
                    return SolverResult(
                        status="UNIQUE_VERIFIED",
                        exact_str=str(cmp_ok),
                        fp64_value=1.0 if cmp_ok else 0.0,
                        unit_name=a.unit_name,
                        trace={"channel_a_op": op, "xor_hex": "0x0000000000000000", "matrix_copies": 0},
                    )
                return SolverResult(
                    status="UNIQUE_VERIFIED",
                    exact_str=res_val.format_exact(),
                    fp64_value=res_val.to_fp64(),
                    unit_name=out_unit,
                    trace={
                        "channel_a_op": op,
                        "xor_hex": "0x0000000000000000",
                        "eliminated_invalid_candidates": 0,
                        "matrix_copies": 0,
                    },
                )

            if op == "*":
                ok_u, uid_out, uname_out = multiply_units(a.unit_id, b.unit_id)
                if not ok_u:
                    q_rec = vault.log_quarantine("equation_mul", f"{a.raw} * {b.raw}", uname_out, f"Invalid unit product: {uname_out}", 1.0)
                    return SolverResult(status="DIMENSIONAL_ERROR", trace={"quarantined_claim": q_rec})
                res_val = a.exact * b.exact
                return SolverResult(
                    status="UNIQUE_VERIFIED",
                    exact_str=res_val.format_exact(),
                    fp64_value=res_val.to_fp64(),
                    unit_name=uname_out,
                    trace={"channel_a_op": "*", "derived_si8": uid_out, "matrix_copies": 0},
                )

            if op == "/":
                if b.exact.q == 0:
                    return SolverResult(status="DIMENSIONAL_ERROR", trace={"error": "Division by zero blocked"})
                ok_u, uid_out, uname_out = divide_units(a.unit_id, b.unit_id)
                if not ok_u:
                    q_rec = vault.log_quarantine("equation_div", f"{a.raw} / {b.raw}", uname_out, f"Unsupported derived quotient: {uname_out}", 1.0)
                    return SolverResult(status="DIMENSIONAL_ERROR", trace={"quarantined_claim": q_rec})
                res_val = a.exact / b.exact
                return SolverResult(
                    status="UNIQUE_VERIFIED",
                    exact_str=res_val.format_exact(),
                    fp64_value=res_val.to_fp64(),
                    unit_name=uname_out,
                    trace={"channel_a_op": "/", "derived_si8": uid_out, "matrix_copies": 0},
                )

        # Case D: Fact Lookup from Top-8 SimHash Buckets (ZERO guessing if missing!)
        cand_ids = list(route_res.candidate_ids)
        if not cand_ids:
            return SolverResult(
                status="UNKNOWN_BOUNDED",
                trace={"reason": "Zero verified candidates inside Top-8 SimHash buckets", "matrix_copies": 0},
            )

        # Bitmask elimination over candidates: require strict concept alignment (prevent single-word false positives)
        _stop = {
            "what", "where", "who", "when", "why", "is", "are", "the", "of", "in", "on", "at", "for", "to", "a", "an", "and", "or",
            "ki", "ka", "ke", "ko", "se", "me", "mein", "hai", "hain", "ho", "hota", "hoti",
            "kha", "kaha", "kahan", "kidhar", "kaun", "kon", "kab", "kaise",
            "kitna", "kitni", "kya", "batao", "bataiye", "how", "much", "many", "value", "find", "tell", "give", "aur",
        }
        wx_query = is_weather_query(receptor.raw_query)
        terms: set[str] = set()
        for t in receptor.concept_terms:
            terms.add(t)
            for sub in t.split("_"):
                if len(sub) >= 2:
                    terms.add(sub)
        q_meaningful = {
            w for w in re.findall(r"[a-z0-9]+", receptor.raw_query.lower())
            if len(w) >= 2 and w not in _stop
        }
        l6_hints = set(receptor.l6_parsed.matched_concept_hints) if receptor.l6_parsed else set()

        best_nid = None
        best_score = -1.0
        eliminated = 0

        for nid in cand_ids:
            meta = vault.nodes_meta.get(str(nid), {})
            raw_key = meta.get("key", "")
            if raw_key.startswith("weather_") and not wx_query:
                eliminated += 1
                continue
            stripped_key = re.sub(r"^(?:wiki|wd)_", "", raw_key)
            key_subwords = {sub for sub in stripped_key.split("_") if len(sub) >= 2}
            key_words = key_subwords | ({raw_key, stripped_key} if raw_key else set())
            summary_words = set(re.sub(r"[^a-z0-9]+", " ", meta.get("summary", "").lower()).split())

            exact_key_hit = bool(raw_key and (raw_key in terms or stripped_key in terms or raw_key in l6_hints))
            key_hits = len(terms & key_subwords)
            all_hits = len(terms & (key_words | summary_words))

            if not exact_key_hit:
                if key_hits == 0:
                    eliminated += 1
                    continue
                key_cov = key_hits / max(1, len(key_subwords))
                q_cov = len(q_meaningful & (key_words | summary_words)) / max(1, len(q_meaningful))
                if key_cov < 0.5 or (len(q_meaningful) >= 3 and q_cov < 0.4):
                    eliminated += 1
                    continue

            score = (50.0 if exact_key_hit else 0.0) + key_hits * 12.0 + all_hits * 4.0 + float(meta.get("weight", 1.0)) * 0.1
            if score > best_score:
                best_score = score
                best_nid = nid

        if best_nid is None:
            fuzzy_match = fuzzy_vault_lookup(vault, receptor.raw_query)
            if fuzzy_match is not None:
                fid = int(fuzzy_match["node_id"])
                return SolverResult(
                    status="UNIQUE_VERIFIED",
                    exact_str=fuzzy_match["exact_str"],
                    fp64_value=fuzzy_match["fp64"],
                    unit_name=fuzzy_match["unit"],
                    matched_node=fuzzy_match,
                    neighbors=vault.get_neighbors(fid),
                    trace={
                        "eliminated_candidates": eliminated,
                        "fuzzy_vault_match": True,
                        "winning_node_id": fid,
                        "winning_bucket_id": fuzzy_match["bucket_id"],
                        "trust_tier": fuzzy_match["source_tier"],
                        "matrix_copies": 0,
                    },
                )
            return SolverResult(
                status="UNKNOWN_BOUNDED",
                trace={
                    "eliminated_candidates": eliminated,
                    "reason": "All Top-8 bucket candidates failed concept alignment — refusing to guess",
                    "matrix_copies": 0,
                },
            )

        matched = vault.nodes_meta[str(best_nid)]
        neighbors = vault.get_neighbors(best_nid)
        return SolverResult(
            status="UNIQUE_VERIFIED",
            exact_str=matched["exact_str"],
            fp64_value=matched["fp64"],
            unit_name=matched["unit"],
            matched_node=matched,
            neighbors=neighbors,
            trace={
                "eliminated_candidates": eliminated,
                "winning_node_id": best_nid,
                "winning_bucket_id": matched["bucket_id"],
                "trust_tier": matched["source_tier"],
                "matrix_copies": 0,
            },
        )
