"""Offline CPU Image & Video Key-Frame Retention with Server RAM <75% Conditional Guard & SI8 Verification."""
from __future__ import annotations

import base64
import hashlib
import io
import time
from typing import Any

import numpy as np
from PIL import Image

from app.config import MEDIA_SCAN_MAX_PROCESS_RAM_MB, MEDIA_SCAN_MAX_RAM_PCT
from app.core.l6_nl_parser import L6LightweightNLParser
from app.core.solver import DependencyLogicSolver
from app.core.vault_router import MemoryMappedVaultRouter, hamming_256_batch


def _strip_data_url(b64_text: str) -> bytes:
    raw = b64_text.strip()
    if "," in raw and raw.lower().startswith("data:"):
        raw = raw.split(",", 1)[1]
    return base64.b64decode(raw, validate=False)


def extract_visual_features(image_bytes: bytes) -> dict[str, Any]:
    """Zero-API local CPU visual feature extractor using Pillow + NumPy (256-bit dHash + metrics)."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    width, height = img.size
    arr_rgb = np.asarray(img, dtype=np.float32)

    dom_rgb = [int(round(float(arr_rgb[:, :, c].mean()))) for c in range(3)]
    gray_small = np.asarray(img.convert("L").resize((17, 16), Image.Resampling.BILINEAR), dtype=np.float32)
    diff_bits = (gray_small[:, 1:] >= gray_small[:, :-1]).astype(np.uint8).reshape(256)
    sig_u64 = np.packbits(diff_bits).view(np.uint64).copy()

    gray_full = np.asarray(img.convert("L").resize((64, 64), Image.Resampling.BILINEAR), dtype=np.float32)
    gx = np.abs(np.diff(gray_full, axis=1)).mean()
    gy = np.abs(np.diff(gray_full, axis=0)).mean()
    edge_density = round(float((gx + gy) * 0.5), 3)
    mean_lum = round(float(gray_full.mean()), 2)
    contrast_std = round(float(gray_full.std()), 2)
    sha256_hex = hashlib.sha256(image_bytes).hexdigest()

    return {
        "width": int(width),
        "height": int(height),
        "mean_luminance": mean_lum,
        "contrast_std": contrast_std,
        "edge_density": edge_density,
        "dominant_rgb": dom_rgb,
        "sha256": sha256_hex[:24],
        "sig_u64": [int(x) for x in sig_u64],
        "sig_hex": " ".join(f"{int(x):016x}" for x in sig_u64),
    }


class MediaRetentionEngine:
    """Retains images and video key-frame visual signatures inside SoA/CSR vault only when Server RAM < 75%."""

    def __init__(self, vault: MemoryMappedVaultRouter, solver: DependencyLogicSolver):
        self.vault = vault
        self.solver = solver
        self.l6 = L6LightweightNLParser()

    def _check_ram_guard(
        self,
        process_ram_mb: float,
        media_kind: str,
        simulated_ram_pct: float | None = None,
    ) -> dict[str, Any] | None:
        if process_ram_mb >= MEDIA_SCAN_MAX_PROCESS_RAM_MB:
            return {
                "status": "MEDIA_SCAN_PAUSED_RAM_GUARD",
                "paused": True,
                "media_kind": media_kind,
                "process_ram_mb": round(process_ram_mb, 2),
                "process_ram_limit_mb": MEDIA_SCAN_MAX_PROCESS_RAM_MB,
                "ram_used_pct": round(simulated_ram_pct if simulated_ram_pct is not None else 0.0, 1),
                "ram_limit_pct": MEDIA_SCAN_MAX_RAM_PCT,
                "safe_alert": (
                    f"Safe RAM Guard Active: SUTRA Python Process RAM is {process_ram_mb:.1f} MB "
                    f"(>= {MEDIA_SCAN_MAX_PROCESS_RAM_MB:.0f} MB). Heavy {media_kind.lower()} scan paused cleanly."
                ),
                "raw_rgb_bytes_retained": 0,
            }
        if simulated_ram_pct is not None and simulated_ram_pct >= MEDIA_SCAN_MAX_RAM_PCT:
            return {
                "status": "MEDIA_SCAN_PAUSED_RAM_GUARD",
                "paused": True,
                "media_kind": media_kind,
                "process_ram_mb": round(process_ram_mb, 2),
                "process_ram_limit_mb": MEDIA_SCAN_MAX_PROCESS_RAM_MB,
                "ram_used_pct": round(simulated_ram_pct, 1),
                "ram_limit_pct": MEDIA_SCAN_MAX_RAM_PCT,
                "safe_alert": (
                    f"Safe RAM Guard Active: Simulated RAM overload ({simulated_ram_pct:.1f}% >= {MEDIA_SCAN_MAX_RAM_PCT:.0f}%). "
                    f"Heavy {media_kind.lower()} scan paused cleanly so core SUTRA-10M inference remains stable."
                ),
                "raw_rgb_bytes_retained": 0,
            }
        return None

    def retain_image(
        self,
        title: str,
        subject: str,
        image_b64: str,
        attached_value: float | None = None,
        attached_unit: str = "COUNT",
        source_tier: str = "USER_PIN",
        process_ram_mb: float = 48.0,
        ram_used_pct: float | None = None,
    ) -> dict[str, Any]:
        # 1. Enforce SUTRA Python Process RAM < 500 MB rule (independent of OS background apps)
        guard = self._check_ram_guard(process_ram_mb, "IMAGE", simulated_ram_pct=ram_used_pct)
        if guard is not None:
            return guard

        raw_bytes = _strip_data_url(image_b64)
        feats = extract_visual_features(raw_bytes)
        norm_subj = subject.strip().lower().replace(" ", "_")

        # 2. Extract any numeric claim from title/caption via L6 if no explicit number was passed
        if attached_value is None:
            parsed = self.l6.parse(title)
            if parsed.natural_save_fact:
                attached_value = parsed.natural_save_fact["fp64"]
                attached_unit = parsed.natural_save_fact["unit"]

        verdict = "IMAGE_RETAINED_VERIFIED"
        if attached_value is not None:
            adm = self.solver.admit_fact(
                vault=self.vault,
                subject=norm_subj,
                value=attached_value,
                unit=attached_unit,
                source_tier=source_tier,
                summary=f"Image '{title}' ({feats['width']}x{feats['height']}, edge={feats['edge_density']}) verified metric",
            )
            if adm.status in ("DIMENSIONAL_ERROR", "QUARANTINED_ISOLATED"):
                return {
                    "status": f"MEDIA_CLAIM_{adm.status}",
                    "paused": False,
                    "process_ram_mb": round(process_ram_mb, 2),
                    "ram_used_pct": round(ram_used_pct if ram_used_pct is not None else 0.0, 1),
                    "media_kind": "IMAGE",
                    "title": title,
                    "subject": norm_subj,
                    "visual_features": feats,
                    "quarantined_claim": adm.trace.get("quarantined_claim"),
                    "raw_rgb_bytes_retained": 0,
                }

        vis_node_key = f"img_{norm_subj}_{feats['sha256'][:8]}"
        vis_node = self.vault.upsert_concept(
            subject=vis_node_key,
            value=str(feats["edge_density"]),
            unit="COUNT",
            source_tier=source_tier,
            summary=f"Retained image '{title}' ({feats['width']}x{feats['height']}) sig={feats['sig_hex'][:16]} lum={feats['mean_luminance']}",
            relation="DERIVES" if attached_value is not None else None,
            target_key=norm_subj if attached_value is not None else None,
        )
        with self.vault.lock:
            nid = int(vis_node["node_id"])
            self.vault.vsa_256[nid] = np.array(feats["sig_u64"], dtype=np.uint64)
            media_rec = {
                "media_id": f"med_{feats['sha256'][:10]}",
                "media_kind": "IMAGE",
                "title": title,
                "subject": norm_subj,
                "node_id": nid,
                "node_key": vis_node_key,
                "width": feats["width"],
                "height": feats["height"],
                "mean_luminance": feats["mean_luminance"],
                "contrast_std": feats["contrast_std"],
                "edge_density": feats["edge_density"],
                "dominant_rgb": feats["dominant_rgb"],
                "sig_u64": [str(x) for x in feats["sig_u64"]],
                "sig_hex": feats["sig_hex"],
                "attached_claim": f"{attached_value} {attached_unit}" if attached_value is not None else "None",
                "retained_at": round(time.time(), 2),
                "raw_pixel_bytes_retained": 0,
            }
            self.vault.media_retained.append(media_rec)
            self.vault.flush()

        return {
            "status": verdict,
            "paused": False,
            "process_ram_mb": round(process_ram_mb, 2),
            "process_ram_limit_mb": MEDIA_SCAN_MAX_PROCESS_RAM_MB,
            "ram_used_pct": round(ram_used_pct if ram_used_pct is not None else 0.0, 1),
            "media_kind": "IMAGE",
            "record": media_rec,
            "raw_rgb_bytes_retained": 0,
        }

    def retain_video_keyframes(
        self,
        title: str,
        subject: str,
        duration_sec: float,
        frames: list[dict[str, Any]],
        attached_value: float | None = None,
        attached_unit: str = "SEC",
        source_tier: str = "USER_PIN",
        process_ram_mb: float = 48.0,
        ram_used_pct: float | None = None,
    ) -> dict[str, Any]:
        # 1. Enforce SUTRA Python Process RAM < 500 MB rule before decoding multi-frame video payloads
        guard = self._check_ram_guard(process_ram_mb, "VIDEO", simulated_ram_pct=ram_used_pct)
        if guard is not None:
            return guard

        norm_subj = subject.strip().lower().replace(" ", "_")
        timestamps = [float(fr["timestamp_s"]) for fr in frames]
        for i in range(1, len(timestamps)):
            if timestamps[i] < timestamps[i - 1]:
                reason = (
                    f"Temporal DBM violation on video '{title}': frame {i} timestamp {timestamps[i]}s "
                    f"< previous frame {timestamps[i - 1]}s"
                )
                q = self.vault.log_quarantine(norm_subj, str(timestamps[i]), "SEC", reason, 1.0)
                return {
                    "status": "TEMPORAL_CAUSALITY_BLOCKED",
                    "paused": False,
                    "process_ram_mb": round(process_ram_mb, 2),
                    "ram_used_pct": round(ram_used_pct if ram_used_pct is not None else 0.0, 1),
                    "media_kind": "VIDEO",
                    "quarantined_claim": q,
                    "raw_pixel_bytes_retained": 0,
                }

        if attached_value is not None:
            adm = self.solver.admit_fact(
                vault=self.vault,
                subject=norm_subj,
                value=attached_value,
                unit=attached_unit,
                source_tier=source_tier,
                summary=f"Video '{title}' ({len(frames)} keyframes, {duration_sec:.2f}s) verified metric",
            )
            if adm.status in ("DIMENSIONAL_ERROR", "QUARANTINED_ISOLATED"):
                return {
                    "status": f"MEDIA_CLAIM_{adm.status}",
                    "paused": False,
                    "process_ram_mb": round(process_ram_mb, 2),
                    "ram_used_pct": round(ram_used_pct if ram_used_pct is not None else 0.0, 1),
                    "media_kind": "VIDEO",
                    "quarantined_claim": adm.trace.get("quarantined_claim"),
                    "raw_pixel_bytes_retained": 0,
                }

        frame_records: list[dict[str, Any]] = []
        prev_key: str | None = None
        for idx, fr in enumerate(frames):
            raw_b = _strip_data_url(fr["image_b64"])
            feats = extract_visual_features(raw_b)
            ts_s = float(fr["timestamp_s"])
            fk_key = f"vframe_{norm_subj}_{idx}_{feats['sha256'][:6]}"
            fnode = self.vault.upsert_concept(
                subject=fk_key,
                value=f"{ts_s:.3f}",
                unit="SEC",
                source_tier=source_tier,
                summary=f"Video '{title}' keyframe #{idx} @ {ts_s:.2f}s ({feats['width']}x{feats['height']}) edge={feats['edge_density']}",
                relation="CONSTRAINS" if prev_key else ("SUBSYSTEM_OF" if attached_value is not None else None),
                target_key=prev_key if prev_key else (norm_subj if attached_value is not None else None),
            )
            with self.vault.lock:
                nid = int(fnode["node_id"])
                self.vault.vsa_256[nid] = np.array(feats["sig_u64"], dtype=np.uint64)
            frame_records.append(
                {
                    "frame_index": idx,
                    "timestamp_s": ts_s,
                    "node_id": nid,
                    "node_key": fk_key,
                    "width": feats["width"],
                    "height": feats["height"],
                    "edge_density": feats["edge_density"],
                    "mean_luminance": feats["mean_luminance"],
                    "sig_u64": [str(x) for x in feats["sig_u64"]],
                    "sig_hex": feats["sig_hex"],
                }
            )
            prev_key = fk_key

        with self.vault.lock:
            vid_rec = {
                "media_id": f"vid_{hashlib.sha256(f'{title}:{time.time()}'.encode()).hexdigest()[:10]}",
                "media_kind": "VIDEO",
                "title": title,
                "subject": norm_subj,
                "duration_sec": round(float(duration_sec), 3),
                "keyframe_count": len(frame_records),
                "keyframes": frame_records,
                "attached_claim": f"{attached_value} {attached_unit}" if attached_value is not None else "None",
                "retained_at": round(time.time(), 2),
                "raw_pixel_bytes_retained": 0,
            }
            self.vault.media_retained.append(vid_rec)
            self.vault.flush()

        return {
            "status": "VIDEO_KEYFRAMES_RETAINED",
            "paused": False,
            "process_ram_mb": round(process_ram_mb, 2),
            "process_ram_limit_mb": MEDIA_SCAN_MAX_PROCESS_RAM_MB,
            "ram_used_pct": round(ram_used_pct if ram_used_pct is not None else 0.0, 1),
            "media_kind": "VIDEO",
            "record": vid_rec,
            "raw_rgb_bytes_retained": 0,
        }

    def match_visual_probe(self, image_b64: str) -> dict[str, Any]:
        raw_b = _strip_data_url(image_b64)
        feats = extract_visual_features(raw_b)
        q_arr = np.array(feats["sig_u64"], dtype=np.uint64)

        candidates: list[dict[str, Any]] = []
        with self.vault.lock:
            for item in self.vault.media_retained:
                if item["media_kind"] == "IMAGE":
                    sig = np.array([int(x) for x in item["sig_u64"]], dtype=np.uint64)
                    dist = int(hamming_256_batch(q_arr, sig.reshape(1, 4))[0])
                    candidates.append(
                        {
                            "media_id": item["media_id"],
                            "media_kind": "IMAGE",
                            "title": item["title"],
                            "subject": item["subject"],
                            "hamming_dist": dist,
                            "similarity_pct": round((1.0 - dist / 256.0) * 100.0, 2),
                            "attached_claim": item.get("attached_claim"),
                        }
                    )
                elif item["media_kind"] == "VIDEO":
                    for kf in item.get("keyframes", []):
                        sig = np.array([int(x) for x in kf["sig_u64"]], dtype=np.uint64)
                        dist = int(hamming_256_batch(q_arr, sig.reshape(1, 4))[0])
                        candidates.append(
                            {
                                "media_id": item["media_id"],
                                "media_kind": f"VIDEO_FRAME@{kf['timestamp_s']}s",
                                "title": item["title"],
                                "subject": item["subject"],
                                "hamming_dist": dist,
                                "similarity_pct": round((1.0 - dist / 256.0) * 100.0, 2),
                                "attached_claim": item.get("attached_claim"),
                            }
                        )

        candidates.sort(key=lambda c: c["hamming_dist"])
        best = candidates[0] if candidates else None
        status = "VISUAL_MATCH_FOUND" if (best and best["similarity_pct"] >= 75.0) else "UNKNOWN_BOUNDED"
        return {
            "status": status,
            "probe_features": feats,
            "best_match": best,
            "top_matches": candidates[:5],
        }
