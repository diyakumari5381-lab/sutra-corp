"""Unified runtime container for SUTRA-Corp engine, media retention, 24x7 public/self-practice workers, watchdog & evening reports."""
from __future__ import annotations

from pathlib import Path
import time
from typing import Any
import uuid

from app.core.boss_engine import BossEngine
from app.core.media_retention import MediaRetentionEngine
from app.core.seed_data import ensure_seed_data
from app.core.solver import DependencyLogicSolver
from app.core.vault_router import MemoryMappedVaultRouter
from app.tiers.rate_limiter import AccessTierManager
from app.workers.auto_3d_generator import Auto3DEngineeringGenerator
from app.workers.background_workers import BackgroundCompanyWorkers
from app.workers.evening_report import generate_evening_report, render_evening_report_markdown
from app.workers.watchdog import WatchdogMonitor, get_process_rss_mb, get_system_ram_info


class SutraCorpRuntime:
    def __init__(self, data_dir: Path | None = None, start_threads: bool = True):
        self.vault = MemoryMappedVaultRouter(data_dir=data_dir)
        ensure_seed_data(self.vault)
        self.solver = DependencyLogicSolver()
        self.boss = BossEngine(self.vault)
        self.media = MediaRetentionEngine(self.vault, self.solver)
        self.tiers = AccessTierManager(default_tier="PRO_ENTERPRISE")
        self.auto_3d = Auto3DEngineeringGenerator()
        self.workers = BackgroundCompanyWorkers(self.vault, cycle_interval_s=8.0)
        self.watchdog = WatchdogMonitor(self.workers, self.boss)

        if not self.vault.auto_3d_models:
            bp1 = self.auto_3d.generate_blueprint(
                title="PRANA-M Cauer Thermal Envelope",
                expression="dT = P * R_th (2.50 W * 4.40 K/W)",
                summary_report="3D thermal coupling manifold showing 2.50 W continuous passive mobile limit below 41.0 C skin wall.",
            )
            bp2 = self.auto_3d.generate_blueprint(
                title="SUTRA-10M Kinetic Energy & Speed Graph",
                expression="KE = 1/2 * m * v^2 (0 ULP Channel-A)",
                summary_report="3D relational verification curve linking exact SI8 mass/velocity invariants across 4-byte CSR edges.",
            )
            self.auto_3d.save_to_vault(self.vault, bp1)
            self.auto_3d.save_to_vault(self.vault, bp2)

        self._threads_started = False
        if start_threads:
            self.start_background()

    def start_background(self) -> None:
        if not self._threads_started:
            self.workers.start()
            self.watchdog.start()
            self._threads_started = True

    def shutdown(self) -> None:
        if self._threads_started:
            self.watchdog.stop()
            self.workers.stop()
            self._threads_started = False
        self.vault.close()

    def handle_chat(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        client_id = str(payload.get("client_id", "default-user"))
        tier = str(payload.get("tier") or self.tiers.active_tier)
        allowed, rl_info = self.tiers.check_and_consume(client_id=client_id, tier_override=tier)
        if not allowed:
            return 429, {
                "status": "RATE_LIMITED",
                "answer_text": f"Anti-spam rate limit reached on {rl_info['display_name']} ({rl_info['rpm_limit']} RPM). Upgrade to Pro/Enterprise or wait for token refill.",
                "zero_ulp": True,
                "tokens_used_world_kb": 0,
                "zero_external_api_lock": True,
                "external_api_calls": 0,
                "latency_ms": 0.1,
                "rate_limit": rl_info,
                "dual_path_trace": {},
            }

        res = self.boss.execute_query(
            query=str(payload["query"]),
            mode=str(payload.get("mode", "text")),
        )
        res["rate_limit"] = rl_info

        # Auto-3D generation whenever Chat discovers a verified formula, equation, or committed fact
        should_gen_3d = (
            res["status"] == "FACT_COMMITTED"
            or (res["status"] == "UNIQUE_VERIFIED" and bool(res.get("detected_formula")))
        )
        if should_gen_3d and rl_info["allow_heavy_auto_3d"]:
            node = res["dual_path_trace"]["step2_solver"].get("matched_node")
            title = f"Chat Discovery: {node['key']}" if node else f"Chat Equation: {res.get('detected_formula') or payload['query'][:36]}"
            expr = f"{node['key']} = {node['exact_str']} {node['unit']}" if node else f"{res.get('detected_formula')} => {res.get('exact_value')} {res.get('unit')}"
            bp = self.auto_3d.generate_blueprint(title=title, expression=expr, tier=tier)
            self.auto_3d.save_to_vault(self.vault, bp)
            res["new_3d_model_id"] = bp["model_id"]

        # Persist Chat Session & Messages into Cloud DB
        session_id = str(payload.get("session_id") or "").strip() or f"chat_{uuid.uuid4().hex[:10]}"
        auto_title = str(payload["query"]).strip()[:46] or "New Chat"
        sess = self.vault.cloud_db.ensure_chat_session(session_id, title=auto_title)
        self.vault.cloud_db.append_chat_message(
            session_id,
            {"role": "user", "mode": str(payload.get("mode", "text")), "text": str(payload["query"])},
        )
        self.vault.cloud_db.append_chat_message(
            session_id,
            {
                "role": "sutra",
                "mode": str(payload.get("mode", "text")),
                "status": res["status"],
                "text": res["answer_text"],
                "latency": res["latency_ms"],
                "tokens": res.get("tokens_used_world_kb", 0),
                "extCalls": res.get("external_api_calls", 0),
                "newModelId": res.get("new_3d_model_id"),
                "trace": res.get("dual_path_trace", {}),
            },
        )
        res["session_id"] = sess["session_id"]
        res["session_title"] = sess["title"]

        return 200, res

    def handle_fact_upsert(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        client_id = str(payload.get("client_id", "default-user"))
        tier = str(payload.get("tier") or self.tiers.active_tier)
        allowed, rl_info = self.tiers.check_and_consume(client_id=client_id, tier_override=tier)
        if not allowed:
            return 429, {"status": "RATE_LIMITED", "rate_limit": rl_info}

        res = self.solver.admit_fact(
            vault=self.vault,
            subject=str(payload["subject"]),
            value=payload["value"],
            unit=str(payload.get("unit", "DIMLESS")),
            source_tier=str(payload.get("source_tier", "USER_PIN")),
            weight=payload.get("weight"),
            relation=payload.get("relation"),
            target_key=payload.get("target"),
        )
        return 200, {
            "status": res.status,
            "exact_str": res.exact_str,
            "fp64_value": res.fp64_value,
            "unit": res.unit_name,
            "matched_node": res.matched_node,
            "trace": res.trace,
            "rate_limit": rl_info,
        }

    def handle_media_image(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        client_id = str(payload.get("client_id", "default-user"))
        tier = str(payload.get("tier") or self.tiers.active_tier)
        allowed, rl_info = self.tiers.check_and_consume(client_id=client_id, tier_override=tier)
        if not allowed:
            return 429, {"status": "RATE_LIMITED", "rate_limit": rl_info}

        proc_ram_mb = payload.get("simulate_process_ram_mb")
        if proc_ram_mb is None:
            proc_ram_mb = get_process_rss_mb()
        sim_ram_pct = payload.get("simulate_ram_pct")

        out = self.media.retain_image(
            title=str(payload["title"]),
            subject=str(payload["subject"]),
            image_b64=str(payload["image_b64"]),
            attached_value=payload.get("attached_value"),
            attached_unit=str(payload.get("attached_unit", "COUNT")),
            source_tier=str(payload.get("source_tier", "USER_PIN")),
            process_ram_mb=float(proc_ram_mb),
            ram_used_pct=float(sim_ram_pct) if sim_ram_pct is not None else None,
        )
        out["rate_limit"] = rl_info
        return 200, out

    def handle_media_video(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        client_id = str(payload.get("client_id", "default-user"))
        tier = str(payload.get("tier") or self.tiers.active_tier)
        allowed, rl_info = self.tiers.check_and_consume(client_id=client_id, tier_override=tier)
        if not allowed:
            return 429, {"status": "RATE_LIMITED", "rate_limit": rl_info}

        proc_ram_mb = payload.get("simulate_process_ram_mb")
        if proc_ram_mb is None:
            proc_ram_mb = get_process_rss_mb()
        sim_ram_pct = payload.get("simulate_ram_pct")

        out = self.media.retain_video_keyframes(
            title=str(payload["title"]),
            subject=str(payload["subject"]),
            duration_sec=float(payload.get("duration_sec", 1.0)),
            frames=list(payload["frames"]),
            attached_value=payload.get("attached_value"),
            attached_unit=str(payload.get("attached_unit", "SEC")),
            source_tier=str(payload.get("source_tier", "USER_PIN")),
            process_ram_mb=float(proc_ram_mb),
            ram_used_pct=float(sim_ram_pct) if sim_ram_pct is not None else None,
        )
        out["rate_limit"] = rl_info
        return 200, out

    def handle_worker_control(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        action = str(payload.get("action", "run_once"))
        tier = str(payload.get("tier") or self.tiers.active_tier)
        spec_allowed = (tier == "PRO_ENTERPRISE")

        if action == "run_once":
            if not spec_allowed:
                return 403, {"status": "TIER_RESTRICTED", "message": "24x7 Autonomous Workers require Pro / Enterprise tier."}
            cycle_out = self.workers.run_single_cycle(tier=tier)
            wd = self.watchdog.check_now()
            return 200, {"status": "OK", "cycle": cycle_out, "watchdog": wd, "workers": self.workers.snapshot()}
        if action == "run_self_practice":
            if not spec_allowed:
                return 403, {"status": "TIER_RESTRICTED", "message": "Autonomous Self-Practice Engine requires Pro / Enterprise tier."}
            sp_out = self.workers.run_self_practice_once(tier=tier)
            wd = self.watchdog.check_now()
            return 200, {"status": "SELF_PRACTICE_DONE", "practice": sp_out, "watchdog": wd, "workers": self.workers.snapshot()}
        if action == "run_public_research":
            if not spec_allowed:
                return 403, {"status": "TIER_RESTRICTED", "message": "Public Knowledge Harvester requires Pro / Enterprise tier."}
            pr_out = self.workers.run_public_research_once(tier=tier)
            wd = self.watchdog.check_now()
            return 200, {"status": "PUBLIC_RESEARCH_DONE", "research": pr_out, "watchdog": wd, "workers": self.workers.snapshot()}
        if action == "simulate_crash":
            crashed = self.workers.simulate_crash(payload.get("worker_name"))
            return 200, {"status": "CRASH_INJECTED", "worker": crashed, "workers": self.workers.snapshot()}
        if action == "restart_all":
            for name in list(self.workers.workers.keys()):
                self.workers.restart_worker(name)
            wd = self.watchdog.check_now()
            return 200, {"status": "RESTARTED", "watchdog": wd, "workers": self.workers.snapshot()}
        if action == "pause":
            self.workers.pause()
            return 200, {"status": "PAUSED", "workers": self.workers.snapshot()}
        if action == "resume":
            self.workers.resume()
            return 200, {"status": "RESUMED", "workers": self.workers.snapshot()}
        return 400, {"status": "BAD_ACTION"}

    def handle_evening_report_generate(self, trigger_mode: str = "MANUAL_ON_DEMAND", send_email: bool = True) -> dict[str, Any]:
        wd = self.watchdog.check_now()
        wk = self.workers.snapshot()
        return generate_evening_report(
            vault=self.vault,
            workers_snapshot=wk,
            watchdog_snapshot=wd,
            trigger_mode=trigger_mode,
            send_email=send_email,
        )

    def get_evening_reports(self) -> dict[str, Any]:
        with self.vault.lock:
            reps = list(reversed(self.vault.evening_reports))
        return {
            "count": len(reps),
            "latest": reps[0] if reps else None,
            "reports": reps,
        }

    def export_evening_report(self, fmt: str = "json") -> tuple[str, str]:
        with self.vault.lock:
            rep = self.vault.evening_reports[-1] if self.vault.evening_reports else None
        if rep is None:
            rep = self.handle_evening_report_generate(trigger_mode="EXPORT_ON_DEMAND", send_email=False)
        if fmt.lower() in ("md", "markdown"):
            return "text/markdown; charset=utf-8", render_evening_report_markdown(rep)
        import json
        return "application/json; charset=utf-8", json.dumps(rep, indent=2)

    def export_vault_backup(self) -> dict[str, Any]:
        snap = self.vault.get_snapshot()
        return {
            "backup_version": "sutra-corp-2.0",
            "exported_at": round(time.time(), 2),
            "cloud_db": snap.get("cloud_db", {}),
            "nodes": snap["nodes"],
            "edge_tuples": list(self.vault.edge_tuples),
            "discovered_formulas": list(self.vault.discovered_formulas),
            "quarantined_conflicts": list(self.vault.quarantined_conflicts),
            "evening_reports": list(self.vault.evening_reports),
        }

    def restore_vault_backup(self, payload: dict[str, Any]) -> dict[str, Any]:
        nodes = payload.get("nodes") or []
        formulas = payload.get("discovered_formulas") or []
        restored = 0
        quarantined = 0
        for n in nodes:
            key = str(n.get("key") or "").strip()
            val = n.get("exact_str") if n.get("exact_str") is not None else n.get("fp64")
            if not key or val is None:
                continue
            adm = self.solver.admit_fact(
                vault=self.vault,
                subject=key,
                value=str(val),
                unit=str(n.get("unit") or "DIMLESS"),
                source_tier=str(n.get("source_tier") or "VERIFIED_FEED"),
                weight=n.get("weight"),
                summary=str(n.get("summary") or ""),
            )
            if adm.status == "FACT_COMMITTED":
                restored += 1
            elif adm.status in ("DIMENSIONAL_ERROR", "QUARANTINED_ISOLATED"):
                quarantined += 1
        with self.vault.lock:
            existing_f = {f.get("subject") for f in self.vault.discovered_formulas}
            for f in formulas:
                if f.get("subject") and f["subject"] not in existing_f:
                    self.vault.discovered_formulas.append(f)
                    self.vault.cloud_db.save_discovered_formula(f)
            self.vault._save_meta()
        return {"status": "RESTORED", "restored_nodes": restored, "quarantined": quarantined, "total_nodes": self.vault.node_count}

    def list_chat_sessions(self) -> list[dict[str, Any]]:
        return self.vault.cloud_db.list_chat_sessions()

    def create_chat_session(self, title: str = "New Chat", session_id: str | None = None) -> dict[str, Any]:
        sid = (session_id or "").strip() or f"chat_{uuid.uuid4().hex[:10]}"
        return self.vault.cloud_db.ensure_chat_session(sid, title=title)

    def get_chat_session(self, session_id: str) -> dict[str, Any] | None:
        return self.vault.cloud_db.get_chat_session_messages(session_id)

    def delete_chat_session(self, session_id: str) -> bool:
        return self.vault.cloud_db.delete_chat_session(session_id)
