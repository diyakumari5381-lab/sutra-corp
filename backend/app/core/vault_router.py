"""16,384-Bucket Bitwise XOR Router + Memory-Mapped SoA Nodes & 4-Byte Packed CSR Persistent Knowledge Graph."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from app.config import (
    DATA_DIR,
    DUPLICATE_SIMHASH_MAX_DIST,
    INITIAL_EDGE_CAPACITY,
    INITIAL_NODE_CAPACITY,
    MAX_CONFLICT_LOG,
    MAX_DUPLICATE_LOG,
    MAX_ROLLBACK_LOG,
    NUM_BUCKETS,
    TOP_K_BUCKETS,
    VSA_WORDS,
)
from app.core.cloud_db import CloudPersistenceAdapter
from app.core.exact_si8 import ExactVal, id_to_unit_name, normalize_unit_name, unit_to_id
from app.core.receptor import compute_whitened_simhash_256
from app.core.split_persistence import SplitPersistence23Bit


# Vectorized uint8 popcount lookup table for sub-millisecond 256-bit XOR Hamming distance
_POPCOUNT_LUT = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)

RELATION_TO_ID: dict[str, int] = {
    "HAS_VALUE": 1,
    "CAUSES": 2,
    "DEPENDS_ON": 3,
    "CONSTRAINS": 4,
    "DERIVES": 5,
    "COLLIDES_WITH": 6,
    "EQUALS_PRODUCT": 7,
    "SUBSYSTEM_OF": 8,
}
ID_TO_RELATION: dict[int, str] = {v: k for k, v in RELATION_TO_ID.items()}

TRUST_TIER_WEIGHTS: dict[str, float] = {
    "USER_PIN": 10.0,
    "HW_SENSOR": 6.0,
    "VERIFIED_FEED": 4.0,
    "UNTRUSTED_CLIENT": 1.0,
}


def pack_csr_edge(target_id: int, rel_id: int) -> np.uint32:
    """Packs target_node_id (25 bits) + relation_id (7 bits) into a single 4-byte uint32."""
    return np.uint32(((rel_id & 0x7F) << 25) | (target_id & 0x1FFFFFF))


def unpack_csr_edge(packed: int) -> tuple[int, int]:
    val = int(packed)
    return (val & 0x1FFFFFF), ((val >> 25) & 0x7F)


def hamming_256_batch(q_words: np.ndarray, matrix_words: np.ndarray) -> np.ndarray:
    """Exact bitwise XOR + LUT popcount distance between one 256-bit key and N x 4 uint64 signatures."""
    xor_arr = np.bitwise_xor(matrix_words, q_words)
    bytes_view = xor_arr.view(np.uint8).reshape(len(matrix_words), 32)
    return _POPCOUNT_LUT[bytes_view].sum(axis=1, dtype=np.int32)


@dataclass
class RouteResult:
    top_buckets: list[dict[str, Any]]
    candidate_ids: list[int]
    route_latency_ms: float
    total_buckets_scanned: int
    total_nodes_in_top8: int


class MemoryMappedVaultRouter:
    """
    Persistent Zero-Token Knowledge Graph backed by binary numpy memory-mapped SoA columns,
    4-byte packed CSR edges, a 16,384-bucket bitwise XOR router, and 23-bit split persistence.
    """

    def __init__(self, data_dir: Path | None = None):
        self.data_dir = Path(data_dir or DATA_DIR)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()

        self.meta_path = self.data_dir / "vault_meta.json"
        self.centroids_path = self.data_dir / "centroids_256.bin"
        self.cap = INITIAL_NODE_CAPACITY
        self.edge_cap = INITIAL_EDGE_CAPACITY

        self._init_centroids()
        self._load_meta()
        self._open_mmaps()
        self.split_persist = SplitPersistence23Bit(self.split_lsb, self.split_msb)
        self.cloud_db = CloudPersistenceAdapter(db_path=self.data_dir / "sutra_cloud.db")
        self._restore_from_cloud_if_needed()

    def _init_centroids(self) -> None:
        if self.centroids_path.exists() and self.centroids_path.stat().st_size == NUM_BUCKETS * VSA_WORDS * 8:
            self.centroids = np.memmap(
                self.centroids_path, dtype=np.uint64, mode="r", shape=(NUM_BUCKETS, VSA_WORDS)
            )
            return

        # Deterministic orthogonal Product-Key 16,384 x 256-bit centroid table via BLAKE2b
        arr = np.zeros((NUM_BUCKETS, VSA_WORDS), dtype=np.uint64)
        for b in range(NUM_BUCKETS):
            digest = hashlib.blake2b(f"SUTRA_BUCKET_{b:05d}".encode("ascii"), digest_size=32).digest()
            arr[b] = np.frombuffer(digest, dtype=np.uint64)
        arr.tofile(self.centroids_path)
        self.centroids = np.memmap(
            self.centroids_path, dtype=np.uint64, mode="r", shape=(NUM_BUCKETS, VSA_WORDS)
        )

    def _ensure_mmap(self, filename: str, dtype: Any, shape: tuple[int, ...]) -> np.memmap:
        path = self.data_dir / filename
        itemsize = np.dtype(dtype).itemsize
        needed_bytes = int(np.prod(shape)) * itemsize
        if not path.exists() or path.stat().st_size < needed_bytes:
            mode = "r+b" if path.exists() else "w+b"
            with open(path, mode) as f:
                if path.stat().st_size < needed_bytes:
                    f.seek(needed_bytes - 1)
                    f.write(b"\x00")
        return np.memmap(path, dtype=dtype, mode="r+", shape=shape)

    def _open_mmaps(self) -> None:
        self.vsa_256 = self._ensure_mmap("vsa_256.bin", np.uint64, (self.cap, VSA_WORDS))
        self.ch_a_fp64 = self._ensure_mmap("ch_a_fp64.bin", np.float64, (self.cap,))
        self.ch_a_si8 = self._ensure_mmap("ch_a_si8.bin", np.uint8, (self.cap,))
        self.bucket_id = self._ensure_mmap("bucket_id.bin", np.uint16, (self.cap,))
        self.trust_weight = self._ensure_mmap("trust_weight.bin", np.float32, (self.cap,))
        self.active_mask = self._ensure_mmap("active_mask.bin", np.uint8, (self.cap,))
        self.split_lsb = self._ensure_mmap("split_lsb_cache.bin", np.int16, (self.cap,))
        self.split_msb = self._ensure_mmap("split_msb_nv.bin", np.int32, (self.cap,))
        self.csr_indptr = self._ensure_mmap("csr_indptr.bin", np.uint32, (self.cap + 1,))
        self.csr_edges = self._ensure_mmap("csr_edges.bin", np.uint32, (self.edge_cap,))

    def _load_meta(self) -> None:
        if self.meta_path.exists():
            with open(self.meta_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        else:
            raw = {}

        self.node_count: int = int(raw.get("node_count", 0))
        self.edge_count: int = int(raw.get("edge_count", 0))
        self.cap = max(INITIAL_NODE_CAPACITY, int(raw.get("node_cap", INITIAL_NODE_CAPACITY)))
        self.edge_cap = max(INITIAL_EDGE_CAPACITY, int(raw.get("edge_cap", INITIAL_EDGE_CAPACITY)))
        self.nodes_meta: dict[str, dict[str, Any]] = raw.get("nodes_meta", {})
        self.key_to_id: dict[str, int] = raw.get("key_to_id", {})
        self.bucket_index: dict[str, list[int]] = raw.get("bucket_index", {})
        self.edge_tuples: list[list[Any]] = raw.get("edge_tuples", [])
        self.quarantined_conflicts: list[dict[str, Any]] = raw.get("quarantined_conflicts", [])
        self.rollback_trail: list[dict[str, Any]] = raw.get("rollback_trail", [])
        self.auto_3d_models: list[dict[str, Any]] = raw.get("auto_3d_models", [])
        self.worker_discoveries: list[dict[str, Any]] = raw.get("worker_discoveries", [])
        self.media_retained: list[dict[str, Any]] = raw.get("media_retained", [])
        self.evening_reports: list[dict[str, Any]] = raw.get("evening_reports", [])
        self.blocked_duplicates: list[dict[str, Any]] = raw.get("blocked_duplicates", [])
        self.discovered_formulas: list[dict[str, Any]] = raw.get("discovered_formulas", [])
        self.trial_rejections_count: int = int(raw.get("trial_rejections_count", 0))
        self.trial_rejection_samples: list[str] = raw.get("trial_rejection_samples", [])

    def _restore_from_cloud_if_needed(self) -> None:
        """Restores verified nodes, conflicts, formulas & evening reports from Cloud DB if ephemeral disk reset."""
        try:
            db_nodes = self.cloud_db.load_all_nodes()
        except Exception:
            return
        restored = 0
        for row in db_nodes:
            k = row.get("node_key")
            if k and k not in self.key_to_id:
                self.upsert_concept(
                    subject=k,
                    value=row.get("exact_str") or str(row.get("fp64") or 0),
                    unit=row.get("unit") or "DIMLESS",
                    source_tier=row.get("source_tier") or "VERIFIED_FEED",
                    weight=row.get("weight"),
                    summary=row.get("summary") or "",
                    sync_cloud=False,
                )
                restored += 1
        if not self.evening_reports:
            try:
                reps = self.cloud_db.load_evening_reports()
                if reps:
                    self.evening_reports = reps
            except Exception:
                pass
        if not self.discovered_formulas:
            try:
                dfs = self.cloud_db.load_discovered_formulas()
                if dfs:
                    self.discovered_formulas = dfs
            except Exception:
                pass
        if restored > 0:
            self.flush()

    def _save_meta(self) -> None:
        payload = {
            "node_count": self.node_count,
            "edge_count": self.edge_count,
            "node_cap": self.cap,
            "edge_cap": self.edge_cap,
            "nodes_meta": self.nodes_meta,
            "key_to_id": self.key_to_id,
            "bucket_index": self.bucket_index,
            "edge_tuples": self.edge_tuples,
            "quarantined_conflicts": self.quarantined_conflicts[-MAX_CONFLICT_LOG:],
            "blocked_duplicates": self.blocked_duplicates[-MAX_DUPLICATE_LOG:],
            "rollback_trail": self.rollback_trail[-MAX_ROLLBACK_LOG:],
            "auto_3d_models": self.auto_3d_models[-64:],
            "worker_discoveries": self.worker_discoveries[-128:],
            "media_retained": self.media_retained[-128:],
            "evening_reports": self.evening_reports[-30:],
            "discovered_formulas": self.discovered_formulas[-64:],
            "trial_rejections_count": self.trial_rejections_count,
            "trial_rejection_samples": self.trial_rejection_samples[-24:],
        }
        tmp_path = self.meta_path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        tmp_path.replace(self.meta_path)

    def flush(self) -> None:
        with self.lock:
            for arr in (
                self.vsa_256,
                self.ch_a_fp64,
                self.ch_a_si8,
                self.bucket_id,
                self.trust_weight,
                self.active_mask,
                self.split_lsb,
                self.split_msb,
                self.csr_indptr,
                self.csr_edges,
            ):
                arr.flush()
            self._save_meta()

    def close(self) -> None:
        with self.lock:
            self.flush()
            for arr in (
                self.centroids,
                self.vsa_256,
                self.ch_a_fp64,
                self.ch_a_si8,
                self.bucket_id,
                self.trust_weight,
                self.active_mask,
                self.split_lsb,
                self.split_msb,
                self.csr_indptr,
                self.csr_edges,
            ):
                mm = getattr(arr, "_mmap", None)
                if mm is not None:
                    mm.close()
            if hasattr(self, "cloud_db") and self.cloud_db is not None:
                self.cloud_db.close()

    def _assign_bucket(self, sig_u64: np.ndarray) -> int:
        dists = hamming_256_batch(sig_u64, self.centroids)
        return int(np.argmin(dists))

    def _rebuild_csr(self) -> None:
        """Packs all directed (src, tgt, rel_id) edges into 4-byte packed CSR mmap arrays."""
        adj: dict[int, list[int]] = {i: [] for i in range(self.node_count)}
        for src, tgt, rel_name in self.edge_tuples:
            rel_id = RELATION_TO_ID.get(rel_name, 1)
            if 0 <= src < self.node_count and 0 <= tgt < self.node_count:
                adj[src].append(int(pack_csr_edge(tgt, rel_id)))

        offset = 0
        for nid in range(self.node_count):
            self.csr_indptr[nid] = np.uint32(offset)
            for packed in adj[nid]:
                if offset < self.edge_cap:
                    self.csr_edges[offset] = np.uint32(packed)
                    offset += 1
        self.csr_indptr[self.node_count] = np.uint32(offset)
        self.edge_count = offset

    def upsert_concept(
        self,
        subject: str,
        value: float | str,
        unit: str,
        source_tier: str = "USER_PIN",
        weight: float | None = None,
        summary: str = "",
        relation: str | None = None,
        target_key: str | None = None,
        sync_cloud: bool = True,
    ) -> dict[str, Any]:
        """Inserts or updates a verified Channel-A/Channel-B node + optional 4-byte CSR edge."""
        with self.lock:
            norm_key = subject.strip().lower().replace(" ", "_")
            exact = ExactVal.from_num(value)
            uname = normalize_unit_name(unit)
            uid = unit_to_id(uname)
            w = float(weight if weight is not None else TRUST_TIER_WEIGHTS.get(source_tier, 4.0))

            sig_vec, _ = compute_whitened_simhash_256(f"{norm_key.replace('_', ' ')} {summary}")
            b_id = self._assign_bucket(sig_vec)

            is_update = norm_key in self.key_to_id
            if is_update:
                nid = int(self.key_to_id[norm_key])
                prev_meta = dict(self.nodes_meta.get(str(nid), {}))
                self._append_rollback_record(
                    op="UPSERT_UPDATE",
                    node_id=nid,
                    prev_fp64=float(self.ch_a_fp64[nid]),
                    prev_si8=int(self.ch_a_si8[nid]),
                    prev_exact=prev_meta.get("exact_str", str(self.ch_a_fp64[nid])),
                    detail=f"Updated {norm_key} from {prev_meta.get('exact_str')} {prev_meta.get('unit')} -> {exact.format_exact()} {uname}",
                )
            else:
                nid = self.node_count
                if nid >= self.cap:
                    raise MemoryError("SoA node capacity reached")
                self.node_count += 1
                self.key_to_id[norm_key] = nid
                self._append_rollback_record(
                    op="INSERT_NODE",
                    node_id=nid,
                    prev_fp64=0.0,
                    prev_si8=0,
                    prev_exact="0",
                    detail=f"Inserted verified node {norm_key} = {exact.format_exact()} {uname}",
                )

            # Remove from old bucket index if bucket changed
            old_b = self.nodes_meta.get(str(nid), {}).get("bucket_id")
            if old_b is not None and old_b != b_id:
                old_list = self.bucket_index.get(str(old_b), [])
                if nid in old_list:
                    old_list.remove(nid)

            self.vsa_256[nid] = sig_vec
            self.ch_a_fp64[nid] = np.float64(exact.to_fp64())
            self.ch_a_si8[nid] = np.uint8(uid)
            self.bucket_id[nid] = np.uint16(b_id)
            self.trust_weight[nid] = np.float32(w)
            self.active_mask[nid] = np.uint8(1)

            b_list = self.bucket_index.setdefault(str(b_id), [])
            if nid not in b_list:
                b_list.append(nid)

            self.nodes_meta[str(nid)] = {
                "node_id": nid,
                "key": norm_key,
                "exact_str": exact.format_exact(),
                "fp64": exact.to_fp64(),
                "unit": id_to_unit_name(uid),
                "si8_id": uid,
                "bucket_id": b_id,
                "source_tier": source_tier,
                "weight": w,
                "summary": summary or f"{norm_key} = {exact.format_exact()} {id_to_unit_name(uid)}",
                "updated_at": time.time(),
            }

            if relation and target_key:
                t_norm = target_key.strip().lower().replace(" ", "_")
                if t_norm in self.key_to_id:
                    tid = int(self.key_to_id[t_norm])
                    edge_item = [nid, tid, relation.upper()]
                    if edge_item not in self.edge_tuples:
                        self.edge_tuples.append(edge_item)

            self._rebuild_csr()
            self.flush()
            node_out = self.nodes_meta[str(nid)]
            if sync_cloud and hasattr(self, "cloud_db") and self.cloud_db is not None:
                try:
                    self.cloud_db.upsert_node(node_out, [int(x) for x in sig_vec])
                except Exception:
                    pass
            return node_out

    def add_edge(self, src_key: str, tgt_key: str, relation: str) -> bool:
        with self.lock:
            s_norm = src_key.strip().lower().replace(" ", "_")
            t_norm = tgt_key.strip().lower().replace(" ", "_")
            if s_norm not in self.key_to_id or t_norm not in self.key_to_id:
                return False
            src_id = int(self.key_to_id[s_norm])
            tgt_id = int(self.key_to_id[t_norm])
            item = [src_id, tgt_id, relation.upper()]
            if item not in self.edge_tuples:
                self.edge_tuples.append(item)
                self._rebuild_csr()
                self.flush()
            return True

    def _append_rollback_record(
        self, op: str, node_id: int, prev_fp64: float, prev_si8: int, prev_exact: str, detail: str
    ) -> None:
        # Mirrors the 16-byte hardware Undo-Trail header (timestamp_u32, node_id_u32, prev_si8_u16, mask_u16, tag_u32)
        self.rollback_trail.append(
            {
                "trail_bytes": 16,
                "ts": round(time.time(), 3),
                "op": op,
                "node_id": node_id,
                "prev_fp64": prev_fp64,
                "prev_si8": prev_si8,
                "prev_exact": prev_exact,
                "detail": detail,
            }
        )

    def log_quarantine(
        self, subject: str, claimed_val: str, claimed_unit: str, reason: str, weight: float
    ) -> dict[str, Any]:
        with self.lock:
            rec = {
                "ts": round(time.time(), 3),
                "subject": subject,
                "claimed_value": claimed_val,
                "claimed_unit": claimed_unit,
                "reason": reason,
                "weight": weight,
                "trail_bytes": 16,
            }
            self.quarantined_conflicts.append(rec)
            self._save_meta()
            if hasattr(self, "cloud_db") and self.cloud_db is not None:
                try:
                    self.cloud_db.save_conflict(rec)
                except Exception:
                    pass
            return rec

    def rollback_last(self, steps: int = 1) -> list[dict[str, Any]]:
        """Reverts up to `steps` node mutations using the 16-byte Undo Trail without cloning SoA arrays."""
        with self.lock:
            reverted: list[dict[str, Any]] = []
            for _ in range(steps):
                if not self.rollback_trail:
                    break
                entry = self.rollback_trail.pop()
                nid = int(entry["node_id"])
                op = entry["op"]
                if op == "UPSERT_UPDATE" and 0 <= nid < self.node_count:
                    self.ch_a_fp64[nid] = np.float64(entry["prev_fp64"])
                    self.ch_a_si8[nid] = np.uint8(entry["prev_si8"])
                    meta = self.nodes_meta.get(str(nid))
                    if meta:
                        meta["exact_str"] = entry["prev_exact"]
                        meta["fp64"] = entry["prev_fp64"]
                        meta["si8_id"] = entry["prev_si8"]
                        meta["unit"] = id_to_unit_name(entry["prev_si8"])
                elif op == "INSERT_NODE" and nid == self.node_count - 1:
                    meta = self.nodes_meta.pop(str(nid), None)
                    if meta:
                        self.key_to_id.pop(meta["key"], None)
                        b_list = self.bucket_index.get(str(meta["bucket_id"]), [])
                        if nid in b_list:
                            b_list.remove(nid)
                    self.active_mask[nid] = np.uint8(0)
                    self.node_count -= 1
                    self.edge_tuples = [e for e in self.edge_tuples if e[0] != nid and e[1] != nid]
                    self._rebuild_csr()
                reverted.append(entry)
            self.flush()
            return reverted

    def route_top8(self, query_words_u64: list[int], query_terms: list[str] | None = None) -> RouteResult:
        """
        16,384-Bucket Bitwise XOR Router: computes Hamming distance to all 16,384 buckets
        and inspects ONLY Top-8 buckets (never scanning the full SoA store).
        """
        t0 = time.perf_counter()
        with self.lock:
            q_arr = np.array(query_words_u64, dtype=np.uint64)
            dists = hamming_256_batch(q_arr, self.centroids)
            top_idx = np.argpartition(dists, TOP_K_BUCKETS)[:TOP_K_BUCKETS]
            top_idx = top_idx[np.argsort(dists[top_idx])]

            top_buckets: list[dict[str, Any]] = []
            cand_ids: list[int] = []
            seen: set[int] = set()

            for bid_np in top_idx:
                bid = int(bid_np)
                members = self.bucket_index.get(str(bid), [])
                top_buckets.append(
                    {
                        "bucket_id": bid,
                        "hamming_dist": int(dists[bid]),
                        "similarity_pct": round((1.0 - float(dists[bid]) / 256.0) * 100.0, 2),
                        "node_count": len(members),
                    }
                )
                for nid in members:
                    if nid not in seen and int(self.active_mask[nid]) == 1:
                        seen.add(nid)
                        cand_ids.append(nid)

            # Term-token secondary check + O(1) multi-word concept_key span lookup (no extra 16k centroid scans)
            if query_terms:
                spans: list[str] = list(query_terms)
                n_qt = len(query_terms)
                for i in range(n_qt):
                    for j in range(i + 2, min(n_qt + 1, i + 5)):
                        spans.append("_".join(query_terms[i:j]))
                for cand_key in spans:
                    if cand_key in self.key_to_id:
                        nid = int(self.key_to_id[cand_key])
                        if nid not in seen and int(self.active_mask[nid]) == 1:
                            seen.add(nid)
                            cand_ids.append(nid)
                qset = set(query_terms)
                for key_str, nid_val in self.key_to_id.items():
                    if len(qset & set(key_str.split("_"))) > 0:
                        nid = int(nid_val)
                        if nid not in seen and int(self.active_mask[nid]) == 1:
                            seen.add(nid)
                            cand_ids.append(nid)

            # Rank candidate nodes inside the selected buckets by 256-bit XOR similarity + lexical match
            scored: list[tuple[float, int]] = []
            terms_set = set(query_terms or [])
            if cand_ids:
                c_sigs = self.vsa_256[cand_ids]
                c_dists = hamming_256_batch(q_arr, c_sigs)
                for idx_c, nid in enumerate(cand_ids):
                    meta = self.nodes_meta.get(str(nid), {})
                    key_tokens = set(meta.get("key", "").split("_"))
                    overlap = len(terms_set & key_tokens)
                    score = float(c_dists[idx_c]) - overlap * 28.0
                    scored.append((score, nid))
                scored.sort(key=lambda x: x[0])

            dt_ms = (time.perf_counter() - t0) * 1000.0
            return RouteResult(
                top_buckets=top_buckets,
                candidate_ids=[nid for _, nid in scored[:12]],
                route_latency_ms=round(dt_ms, 3),
                total_buckets_scanned=NUM_BUCKETS,
                total_nodes_in_top8=len(cand_ids),
            )

    def get_neighbors(self, node_id: int) -> list[dict[str, Any]]:
        """Reads 4-byte packed CSR slice for 1-hop typed relations."""
        with self.lock:
            if node_id < 0 or node_id >= self.node_count:
                return []
            start = int(self.csr_indptr[node_id])
            end = int(self.csr_indptr[node_id + 1])
            out = []
            for idx in range(start, end):
                tgt, rel_id = unpack_csr_edge(int(self.csr_edges[idx]))
                tgt_meta = self.nodes_meta.get(str(tgt), {})
                out.append(
                    {
                        "target_id": tgt,
                        "target_key": tgt_meta.get("key", f"node_{tgt}"),
                        "relation": ID_TO_RELATION.get(rel_id, "RELATED"),
                        "value": tgt_meta.get("exact_str"),
                        "unit": tgt_meta.get("unit"),
                    }
                )
            return out

    def check_duplicate_256(
        self, subject: str, value: float | str, unit: str, summary: str = ""
    ) -> tuple[bool, dict[str, Any] | None]:
        """
        256-bit SimHash Duplicate Blocker: prevents background research/practice loops
        from inserting redundant facts or near-duplicate summaries (Hamming <= DUPLICATE_SIMHASH_MAX_DIST).
        """
        with self.lock:
            norm_key = subject.strip().lower().replace(" ", "_")
            in_exact = ExactVal.from_num(value)
            in_unit = normalize_unit_name(unit)

            # 1. Exact canonical key + exact value + same unit match -> immediate duplicate
            existing_nid = self.key_to_id.get(norm_key)
            if existing_nid is not None:
                ex = self.nodes_meta.get(str(existing_nid), {})
                ex_exact = ExactVal.from_num(ex.get("exact_str", "0"))
                if ex.get("unit") == in_unit and ex_exact.q == in_exact.q:
                    rec = {
                        "ts": round(time.time(), 2),
                        "subject": norm_key,
                        "value": f"{in_exact.format_exact()} {in_unit}",
                        "matched_key": norm_key,
                        "hamming_dist": 0,
                        "reason": f"Exact duplicate fact already locked in Vault ({norm_key} = {in_exact.format_exact()} {in_unit})",
                    }
                    self.blocked_duplicates.append(rec)
                    self._save_meta()
                    return True, rec

            # 2. Vectorized 256-bit SimHash proximity check across existing nodes with matching unit & value
            if self.node_count > 0:
                sig_vec, _ = compute_whitened_simhash_256(f"{norm_key.replace('_', ' ')} {summary}")
                dists = hamming_256_batch(sig_vec, self.vsa_256[: self.node_count])
                min_idx = int(np.argmin(dists))
                min_dist = int(dists[min_idx])
                if min_dist <= DUPLICATE_SIMHASH_MAX_DIST:
                    m = self.nodes_meta.get(str(min_idx), {})
                    if m.get("unit") == in_unit and ExactVal.from_num(m.get("exact_str", "0")).q == in_exact.q:
                        rec = {
                            "ts": round(time.time(), 2),
                            "subject": norm_key,
                            "value": f"{in_exact.format_exact()} {in_unit}",
                            "matched_key": m.get("key"),
                            "hamming_dist": min_dist,
                            "reason": f"256-bit SimHash duplicate blocked (Hamming={min_dist}/{DUPLICATE_SIMHASH_MAX_DIST} vs '{m.get('key')}')",
                        }
                        self.blocked_duplicates.append(rec)
                        self._save_meta()
                        return True, rec
        return False, None

    def get_snapshot(self) -> dict[str, Any]:
        with self.lock:
            nodes_list = []
            for nid in range(self.node_count):
                meta = dict(self.nodes_meta.get(str(nid), {}))
                if meta:
                    meta["split_lsb"] = int(self.split_lsb[nid])
                    meta["split_msb"] = int(self.split_msb[nid])
                    meta["split_combined_23b"] = self.split_persist.combine(nid)
                    meta["neighbors"] = self.get_neighbors(nid)
                    nodes_list.append(meta)

            soa_bytes = (
                self.node_count * (32 + 8 + 1 + 2 + 4 + 1 + 2 + 4)
                + self.edge_count * 4
                + (self.node_count + 1) * 4
            )
            return {
                "data_dir": str(self.data_dir),
                "cloud_db": self.cloud_db.stats() if hasattr(self, "cloud_db") else {},
                "node_count": self.node_count,
                "discovered_formulas_count": len(self.discovered_formulas),
                "trial_rejections_count": self.trial_rejections_count,
                "discovered_formulas": list(reversed(self.discovered_formulas[-20:])),
                "edge_count": self.edge_count,
                "bucket_capacity": NUM_BUCKETS,
                "active_buckets": sum(1 for v in self.bucket_index.values() if v),
                "compact_active_bytes": soa_bytes,
                "split_persistence": self.split_persist.stats(),
                "nodes": nodes_list,
                "quarantined_conflicts": list(reversed(self.quarantined_conflicts[-25:])),
                "blocked_duplicates": list(reversed(self.blocked_duplicates[-25:])),
                "rollback_trail": list(reversed(self.rollback_trail[-25:])),
            }
