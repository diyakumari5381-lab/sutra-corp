"""Basic/Free vs Pro/Enterprise Access Tiers and Anti-Spam Token-Bucket Rate Limiter."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any

from app.config import TIERS, TierSpec


@dataclass
class _BucketState:
    tokens: float
    last_refill: float
    allowed_count: int = 0
    blocked_count: int = 0


class AccessTierManager:
    def __init__(self, default_tier: str = "PRO_ENTERPRISE"):
        self.lock = threading.RLock()
        self.active_tier: str = default_tier if default_tier in TIERS else "PRO_ENTERPRISE"
        self.clients: dict[str, _BucketState] = {}

    def set_tier(self, tier: str) -> TierSpec:
        if tier not in TIERS:
            raise ValueError(f"Unknown tier: {tier}")
        with self.lock:
            self.active_tier = tier
            # Reset client burst to match newly selected tier immediately for predictable UX
            spec = TIERS[tier]
            now = time.monotonic()
            for st in self.clients.values():
                st.tokens = min(float(spec.burst_tokens), st.tokens)
                st.last_refill = now
            return spec

    def check_and_consume(self, client_id: str, tier_override: str | None = None) -> tuple[bool, dict[str, Any]]:
        tier_name = tier_override if tier_override in TIERS else self.active_tier
        spec = TIERS[tier_name]
        with self.lock:
            now = time.monotonic()
            st = self.clients.get(client_id)
            if st is None:
                st = _BucketState(tokens=float(spec.burst_tokens), last_refill=now)
                self.clients[client_id] = st
            else:
                elapsed = max(0.0, now - st.last_refill)
                refill_rate = spec.requests_per_minute / 60.0
                st.tokens = min(float(spec.burst_tokens), st.tokens + elapsed * refill_rate)
                st.last_refill = now

            if st.tokens >= 1.0:
                st.tokens -= 1.0
                st.allowed_count += 1
                allowed = True
            else:
                st.blocked_count += 1
                allowed = False

            return allowed, {
                "tier": spec.name,
                "display_name": spec.display_name,
                "allowed": allowed,
                "remaining_tokens": round(st.tokens, 2),
                "burst_capacity": spec.burst_tokens,
                "rpm_limit": spec.requests_per_minute,
                "allowed_count": st.allowed_count,
                "blocked_count": st.blocked_count,
                "allow_background_workers": spec.allow_background_workers,
                "allow_heavy_auto_3d": spec.allow_heavy_auto_3d,
                "allow_media_retention": spec.allow_media_retention,
                "zero_external_api_lock": True,
            }

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            spec = TIERS[self.active_tier]
            return {
                "active_tier": spec.name,
                "zero_external_api_lock": True,
                "tiers": {
                    k: {
                        "name": v.name,
                        "display_name": v.display_name,
                        "requests_per_minute": v.requests_per_minute,
                        "burst_tokens": v.burst_tokens,
                        "allow_background_workers": v.allow_background_workers,
                        "allow_heavy_auto_3d": v.allow_heavy_auto_3d,
                        "allow_media_retention": v.allow_media_retention,
                        "max_auto_3d_objects": v.max_auto_3d_objects,
                    }
                    for k, v in TIERS.items()
                },
                "clients": {
                    cid: {
                        "remaining_tokens": round(st.tokens, 2),
                        "allowed_count": st.allowed_count,
                        "blocked_count": st.blocked_count,
                    }
                    for cid, st in self.clients.items()
                },
            }
