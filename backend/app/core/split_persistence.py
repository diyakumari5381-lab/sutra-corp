"""23-Bit Split Persistence: 8-bit volatile fast LSB cache + 16-bit non-volatile MSB store (+/-96 carry & >=420 Hz rate limit)."""
from __future__ import annotations

import time
from dataclasses import dataclass
import numpy as np

from app.config import SPLIT_CARRY_THRESHOLD, SPLIT_MIN_INTERVAL_S, SPLIT_RATE_LIMIT_HZ


@dataclass
class SplitUpdateReport:
    node_id: int
    accepted_delta: int
    bypassed_via_rate_limit: int
    lsb_before: int
    lsb_after: int
    msb_before: int
    msb_after: int
    carry_events: int
    nv_writes: int
    combined_23b_value: int
    total_writes_all_nodes: int
    bypass_ratio: float


class SplitPersistence23Bit:
    """
    Implements dual-tier 23-bit hysteresis persistence over mmap arrays:
      - Lower 8-bit volatile cache (`lsb_cache`, int16 working register clamped to +-96 before carry)
      - Upper 16-bit non-volatile persistent store (`msb_nv`, int32 stored/flushed cleanly)
    High-frequency updates (>= 420 Hz / < 2.38 ms apart) coalesce in volatile cache and trigger a bypass counter,
    protecting non-volatile STT-MRAM / RRAM / Flash from write-wear.
    """

    def __init__(self, lsb_mmap: np.memmap, msb_mmap: np.memmap):
        self.lsb = lsb_mmap
        self.msb = msb_mmap
        self.last_flush_ts: dict[int, float] = {}
        self.total_updates: int = 0
        self.total_nv_writes: int = 0
        self.total_bypassed: int = 0
        self.total_carries: int = 0

    def combine(self, node_id: int) -> int:
        return int(self.msb[node_id]) * SPLIT_CARRY_THRESHOLD + int(self.lsb[node_id])

    def apply_update(
        self,
        node_id: int,
        delta_lsb: int,
        burst_count: int = 1,
        simulated_hz: float = 1000.0,
    ) -> SplitUpdateReport:
        if node_id < 0 or node_id >= len(self.lsb):
            raise IndexError(f"node_id {node_id} out of capacity")

        lsb_before = int(self.lsb[node_id])
        msb_before = int(self.msb[node_id])
        carries = 0
        nv_writes_here = 0
        bypassed_here = 0

        now = time.monotonic()
        step_dt = 1.0 / max(simulated_hz, 1.0)
        last_nv_t = self.last_flush_ts.get(node_id, now - 1.0)

        for i in range(burst_count):
            t_sim = now + i * step_dt
            self.total_updates += 1
            cur_lsb = int(self.lsb[node_id]) + int(delta_lsb)

            # Check +-96 overflow carry into 16-bit NV MSB tier
            while cur_lsb >= SPLIT_CARRY_THRESHOLD or cur_lsb <= -SPLIT_CARRY_THRESHOLD:
                sign = 1 if cur_lsb >= SPLIT_CARRY_THRESHOLD else -1
                cur_lsb -= sign * SPLIT_CARRY_THRESHOLD
                # Apply >= 420 Hz rate-limiter guard on non-volatile writes
                if (t_sim - last_nv_t) >= SPLIT_MIN_INTERVAL_S or simulated_hz < SPLIT_RATE_LIMIT_HZ:
                    self.msb[node_id] = np.int32(int(self.msb[node_id]) + sign)
                    last_nv_t = t_sim
                    carries += 1
                    nv_writes_here += 1
                    self.total_carries += 1
                    self.total_nv_writes += 1
                else:
                    # Coalesce inside volatile 8-bit tier instead of thrashing NV storage
                    bypassed_here += 1
                    self.total_bypassed += 1

            # Also count sub-threshold updates staying purely in SRAM/volatile LSB as NV-bypassed
            if abs(int(self.lsb[node_id]) + int(delta_lsb)) < SPLIT_CARRY_THRESHOLD:
                bypassed_here += 1
                self.total_bypassed += 1

            self.lsb[node_id] = np.int16(cur_lsb)

        self.last_flush_ts[node_id] = last_nv_t
        if nv_writes_here > 0:
            self.msb.flush()

        bypass_ratio = float(self.total_bypassed) / max(1, self.total_updates)
        return SplitUpdateReport(
            node_id=node_id,
            accepted_delta=delta_lsb * burst_count,
            bypassed_via_rate_limit=bypassed_here,
            lsb_before=lsb_before,
            lsb_after=int(self.lsb[node_id]),
            msb_before=msb_before,
            msb_after=int(self.msb[node_id]),
            carry_events=carries,
            nv_writes=nv_writes_here,
            combined_23b_value=self.combine(node_id),
            total_writes_all_nodes=self.total_updates,
            bypass_ratio=bypass_ratio,
        )

    def stats(self) -> dict:
        return {
            "carry_threshold": SPLIT_CARRY_THRESHOLD,
            "rate_limit_hz": SPLIT_RATE_LIMIT_HZ,
            "min_nv_interval_ms": round(SPLIT_MIN_INTERVAL_S * 1000.0, 3),
            "total_updates": self.total_updates,
            "total_carries": self.total_carries,
            "total_nv_writes": self.total_nv_writes,
            "total_bypassed": self.total_bypassed,
            "bypass_ratio": round(float(self.total_bypassed) / max(1, self.total_updates), 4),
        }
