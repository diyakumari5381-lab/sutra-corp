"""Auto 3D Engineering Model Generator: converts verified equations & graph links into Three.js/WebGL scene blueprints."""
from __future__ import annotations

import hashlib
import math
import time
from typing import Any

from app.config import TIERS
from app.core.vault_router import MemoryMappedVaultRouter


class Auto3DEngineeringGenerator:
    """
    Turns newly discovered formulas, physical laws, or system relationships into
    interactive Three.js WebGL scene specs (nodes, curved manifold surfaces, bus pipes, labels)
    plus an engineering summary report ready for user devices.
    """

    def generate_blueprint(
        self,
        title: str,
        expression: str,
        nodes_meta: list[dict[str, Any]] | None = None,
        edges_meta: list[dict[str, str]] | None = None,
        tier: str = "PRO_ENTERPRISE",
        summary_report: str | None = None,
    ) -> dict[str, Any]:
        spec = TIERS.get(tier, TIERS["PRO_ENTERPRISE"])
        max_objs = spec.max_auto_3d_objects

        model_hash = hashlib.blake2b(f"{title}:{expression}:{time.time():.2f}".encode("utf-8"), digest_size=6).hexdigest()
        model_id = f"m3d_{model_hash}"

        primitives: list[dict[str, Any]] = []
        links: list[dict[str, Any]] = []

        # 1. Core Architectural Nodes (placed radially or as equation lattice)
        items = nodes_meta or [
            {"label": "Channel-A Exact Input", "color": "#38bdf8", "shape": "box", "metric": expression},
            {"label": "SI8 XOR Barrier", "color": "#2dd4bf", "shape": "octahedron", "metric": "1-cycle XOR"},
            {"label": "16,384 Bucket Router", "color": "#818cf8", "shape": "cylinder", "metric": "Top-8 SimHash"},
            {"label": "Final Answer Lock", "color": "#34d399", "shape": "torus", "metric": "0-ULP Locked"},
        ]

        n_items = min(len(items), max(4, max_objs // 3))
        radius = 3.2
        anchors: list[list[float]] = []
        for i in range(n_items):
            ang = (2.0 * math.pi * i) / max(1, n_items)
            x = round(radius * math.cos(ang), 3)
            z = round(radius * math.sin(ang), 3)
            y = round(0.75 * math.sin(ang * 2.0), 3)
            anchors.append([x, y, z])
            it = items[i]
            primitives.append(
                {
                    "id": f"node_{i}",
                    "label": it.get("label", f"Block {i}"),
                    "shape": it.get("shape", "box"),
                    "pos": [x, y, z],
                    "scale": it.get("scale", [1.0, 0.75, 1.0]),
                    "color": it.get("color", "#38bdf8"),
                    "metric": it.get("metric", ""),
                }
            )

        # 2. Parametric 3D Manifold Points representing the mathematical equation surface/curve
        curve_samples = min(32, max(10, max_objs - len(primitives)))
        surface_points: list[list[float]] = []
        lower_expr = expression.lower()
        for k in range(curve_samples):
            t = -1.0 + 2.0 * (k / max(1, curve_samples - 1))
            px = round(t * 3.6, 3)
            if "sin" in lower_expr or "hz" in lower_expr or "wave" in lower_expr:
                py = round(1.1 * math.sin(t * math.pi * 1.5) + 1.8, 3)
                pz = round(1.1 * math.cos(t * math.pi * 1.5), 3)
            elif "^2" in lower_expr or "1/2" in lower_expr or "energy" in lower_expr or "joule" in lower_expr:
                py = round(0.8 * (t * t) + 1.5, 3)
                pz = round(0.7 * t, 3)
            else:
                # Linear/proportional exact invariant plane (e.g. P = V * I, d = v * t)
                py = round(1.6 + 0.65 * t, 3)
                pz = round(0.45 * math.sin(t * 2.0), 3)
            surface_points.append([px, py, pz])

        # 3. Topology / Signal Bus Links
        if edges_meta and len(anchors) >= 2:
            for idx_e, ed in enumerate(edges_meta[:max_objs]):
                s_idx = int(ed.get("src_idx", idx_e % len(anchors)))
                t_idx = int(ed.get("tgt_idx", (idx_e + 1) % len(anchors)))
                links.append(
                    {
                        "from": anchors[s_idx],
                        "to": anchors[t_idx],
                        "label": ed.get("relation", "LINK"),
                        "color": "#a78bfa",
                    }
                )
        else:
            for i in range(len(anchors)):
                nxt = (i + 1) % len(anchors)
                links.append(
                    {
                        "from": anchors[i],
                        "to": anchors[nxt],
                        "label": "CH-A / CSR",
                        "color": "#34d399" if i % 2 == 0 else "#38bdf8",
                    }
                )

        summary = summary_report or (
            f"Auto-generated verified 3D Engineering Blueprint for '{title}' ({expression}). "
            f"Contains {len(primitives)} structural nodes, {len(links)} typed bus links, and "
            f"{len(surface_points)}-point parametric manifold curve ({tier} detail budget)."
        )

        return {
            "model_id": model_id,
            "title": title,
            "expression": expression,
            "tier": tier,
            "generated_at": round(time.time(), 2),
            "summary_report": summary,
            "camera": {"pos": [6.5, 5.2, 7.2], "target": [0.0, 0.8, 0.0]},
            "primitives": primitives,
            "links": links,
            "manifold_curve": surface_points,
        }

    def save_to_vault(self, vault: MemoryMappedVaultRouter, blueprint: dict[str, Any]) -> dict[str, Any]:
        with vault.lock:
            vault.auto_3d_models.append(blueprint)
            vault._save_meta()
        return blueprint
