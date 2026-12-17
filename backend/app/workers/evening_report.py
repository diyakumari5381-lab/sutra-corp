"""Automatic Daily Evening Summary Report Generator (Shaam Ki Report) + JSON/Markdown Export + Free SMTP Email."""
from __future__ import annotations

import datetime as dt
from email.message import EmailMessage
import logging
import os
import smtplib
import time
from typing import Any

from app.core.vault_router import MemoryMappedVaultRouter

logger = logging.getLogger("sutra.evening_report")


def send_evening_report_email(report: dict[str, Any]) -> dict[str, Any]:
    """
    Optionally emails the Evening Summary Report via Python's built-in smtplib (e.g. Gmail SMTP).
    Reads SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, and REPORT_TO_EMAIL from environment variables.
    Fails gracefully with a log message if env vars are missing or delivery fails.
    """
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_port_raw = os.environ.get("SMTP_PORT", "").strip()
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    report_to = os.environ.get("REPORT_TO_EMAIL", "").strip()

    missing = [
        name
        for name, val in (
            ("SMTP_HOST", smtp_host),
            ("SMTP_PORT", smtp_port_raw),
            ("SMTP_USER", smtp_user),
            ("SMTP_PASS", smtp_pass),
            ("REPORT_TO_EMAIL", report_to),
        )
        if not val
    ]
    if missing:
        msg = f"Evening report SMTP email skipped: missing environment variable(s): {', '.join(missing)}"
        logger.info(msg)
        return {"sent": False, "status": "SKIPPED_MISSING_ENV", "missing": missing, "message": msg}

    try:
        smtp_port = int(smtp_port_raw)
    except ValueError:
        msg = f"Evening report SMTP email skipped: invalid SMTP_PORT '{smtp_port_raw}'"
        logger.warning(msg)
        return {"sent": False, "status": "FAILED_INVALID_PORT", "message": msg}

    recipients = [addr.strip() for addr in report_to.split(",") if addr.strip()]
    if not recipients:
        msg = "Evening report SMTP email skipped: REPORT_TO_EMAIL has no valid recipient"
        logger.info(msg)
        return {"sent": False, "status": "SKIPPED_MISSING_ENV", "missing": ["REPORT_TO_EMAIL"], "message": msg}

    md_body = render_evening_report_markdown(report)
    msg_obj = EmailMessage()
    msg_obj["Subject"] = f"SUTRA-Corp Evening Report ({report.get('date')}) - {report.get('report_id')}"
    msg_obj["From"] = smtp_user
    msg_obj["To"] = ", ".join(recipients)
    msg_obj.set_content(f"{report.get('headline', '')}\n\n{md_body}")

    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=12.0) as server:
                server.ehlo()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg_obj)
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=12.0) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg_obj)
        ok_msg = f"Evening report emailed via {smtp_host}:{smtp_port} to {', '.join(recipients)}"
        logger.info(ok_msg)
        return {
            "sent": True,
            "status": "SENT",
            "host": smtp_host,
            "port": smtp_port,
            "to": recipients,
            "message": ok_msg,
        }
    except Exception as exc:
        err_msg = f"Evening report SMTP email failed gracefully ({smtp_host}:{smtp_port}): {exc}"
        logger.warning(err_msg)
        return {
            "sent": False,
            "status": "FAILED",
            "host": smtp_host,
            "port": smtp_port,
            "message": err_msg,
        }


def generate_evening_report(
    vault: MemoryMappedVaultRouter,
    workers_snapshot: dict[str, Any],
    watchdog_snapshot: dict[str, Any],
    trigger_mode: str = "MANUAL_ON_DEMAND",
    send_email: bool = True,
) -> dict[str, Any]:
    """
    Compiles the daily Evening Summary Report covering today's unique verified facts,
    self-discovered symbolic formulas + trial rejections, blocked duplicates + conflicts,
    80/20 worker ratio, scanned images/videos, new 3D models, and server health.
    """
    now_local = dt.datetime.now()
    date_str = now_local.strftime("%Y-%m-%d")
    time_str = now_local.strftime("%H:%M:%S")
    midnight_ts = dt.datetime.combine(now_local.date(), dt.time.min).timestamp()

    with vault.lock:
        today_discoveries = [
            d for d in vault.worker_discoveries
            if float(d.get("ts", 0.0)) >= midnight_ts and d.get("status") in ("COMMITTED", "FACT_COMMITTED")
        ]
        today_models = [
            m for m in vault.auto_3d_models
            if float(m.get("generated_at", 0.0)) >= midnight_ts
        ]
        today_formulas = [
            f for f in vault.discovered_formulas
            if float(f.get("ts", 0.0)) >= midnight_ts
        ]
        trial_rejections = vault.trial_rejections_count
        rejection_samples = list(reversed(vault.trial_rejection_samples[-5:]))
        all_media = list(vault.media_retained)
        img_count = sum(1 for m in all_media if m.get("media_kind") == "IMAGE")
        vid_list = [m for m in all_media if m.get("media_kind") == "VIDEO"]
        vid_count = len(vid_list)
        keyframe_count = sum(int(m.get("keyframe_count", 0)) for m in vid_list)
        blocked_conflicts = len(vault.quarantined_conflicts)
        blocked_duplicates = len(vault.blocked_duplicates)
        latest_blocked = list(reversed(vault.quarantined_conflicts[-3:]))
        sp_stats = vault.split_persist.stats()
        node_count = vault.node_count
        edge_count = vault.edge_count
        cloud_stats = vault.cloud_db.stats() if hasattr(vault, "cloud_db") else {}

    worker_list = workers_snapshot.get("workers", [])
    practice_cycles = sum(
        int(w.get("cycles_completed", 0))
        for w in worker_list
        if w.get("name") == "SelfPracticeEngine"
    )
    ratio_80_20 = workers_snapshot.get("ratio_80_20", {"ingestion_pct": 80.0, "audit_pct": 20.0})

    rss_mb = watchdog_snapshot.get("rss_mb", 0.0)
    rss_cap = watchdog_snapshot.get("rss_limit_mb", 480.0)
    ram_pct = watchdog_snapshot.get("ram_used_pct", 0.0)
    wd_status = watchdog_snapshot.get("status", "HEALTHY")
    lat_ms = watchdog_snapshot.get("last_query_latency_ms", 0.0)
    therm_c = watchdog_snapshot.get("thermal_c", 35.0)

    headline = (
        f"Shaam Ki Evening Report ({date_str} {time_str}) — "
        f"{len(today_discoveries)} Unique Facts | "
        f"{len(today_formulas)} Self-Discovered Formulas ({trial_rejections} Invalid Trials Rejected) | "
        f"{blocked_duplicates} Dups + {blocked_conflicts} Conflicts Blocked | "
        f"{img_count} Images + {vid_count} Videos ({keyframe_count} Frames) | "
        f"{len(today_models)} New 3D Models | "
        f"Process RAM {rss_mb} MB ({wd_status})"
    )

    report = {
        "report_id": f"eve_{date_str}_{int(time.time()) % 100000}",
        "date": date_str,
        "generated_at_str": time_str,
        "generated_ts": round(time.time(), 2),
        "trigger_mode": trigger_mode,
        "zero_external_api": True,
        "headline": headline,
        "summary": {
            "today_new_discoveries_count": len(today_discoveries),
            "today_discoveries": today_discoveries[-8:],
            "self_discovered_formulas_count": len(today_formulas),
            "self_discovered_formulas": today_formulas[-6:],
            "trial_rejections_count": trial_rejections,
            "trial_rejection_samples": rejection_samples,
            "ratio_80_20": ratio_80_20,
            "today_new_3d_models_count": len(today_models),
            "self_practice_cycles": practice_cycles,
            "retained_images_count": img_count,
            "retained_videos_count": vid_count,
            "retained_keyframes_count": keyframe_count,
            "blocked_conflicts_count": blocked_conflicts,
            "blocked_duplicates_count": blocked_duplicates,
            "latest_blocked_conflicts": latest_blocked,
            "total_soa_nodes": node_count,
            "total_csr_edges": edge_count,
            "auto_3d_models_count": len(vault.auto_3d_models),
            "cloud_db": cloud_stats,
            "server_health": {
                "watchdog_status": wd_status,
                "rss_mb": rss_mb,
                "rss_limit_mb": rss_cap,
                "ram_used_pct": ram_pct,
                "last_latency_ms": lat_ms,
                "thermal_c": therm_c,
                "auto_restarts": watchdog_snapshot.get("total_auto_restarts", 0),
                "split_bypass_pct": round(sp_stats.get("bypass_ratio", 0.0) * 100.0, 1),
            },
        },
    }

    if send_email:
        report["email_delivery"] = send_evening_report_email(report)
    else:
        report["email_delivery"] = {"sent": False, "status": "SKIPPED_DISABLED", "message": "Email delivery disabled for export."}

    with vault.lock:
        vault.evening_reports.append(report)
        vault._save_meta()
        if hasattr(vault, "cloud_db") and vault.cloud_db is not None:
            try:
                vault.cloud_db.save_evening_report(report)
            except Exception:
                pass
    return report


def render_evening_report_markdown(report: dict[str, Any]) -> str:
    s = report.get("summary", {})
    hp = s.get("server_health", {})
    lines = [
        f"# SUTRA-Corp Evening Summary Report (`{report.get('report_id')}`)",
        "",
        f"- **Date / Time:** {report.get('date')} {report.get('generated_at_str')} ({report.get('trigger_mode')})",
        f"- **Headline:** {report.get('headline')}",
        "",
        "## Knowledge Growth & 80/20 Autonomous Pipeline",
        f"- **Unique Facts Learned Today:** {s.get('today_new_discoveries_count', 0)}",
        f"- **Self-Discovered Symbolic Formulas Today:** {s.get('self_discovered_formulas_count', 0)}",
        f"- **Invalid Trial & Error Combinations Rejected:** {s.get('trial_rejections_count', 0)}",
        f"- **Blocked Duplicates (256b SimHash):** {s.get('blocked_duplicates_count', 0)}",
        f"- **Quarantined Conflicts (SI8 / Soft Max-CSP):** {s.get('blocked_conflicts_count', 0)}",
        f"- **Total Persistent SoA Nodes / 4B CSR Edges:** {s.get('total_soa_nodes', 0)} / {s.get('total_csr_edges', 0)}",
        f"- **Retained Media:** {s.get('retained_images_count', 0)} Images, {s.get('retained_videos_count', 0)} Videos ({s.get('retained_keyframes_count', 0)} Frames)",
        f"- **New 3D WebGL Models Today:** {s.get('today_new_3d_models_count', 0)}",
        "",
        "## Self-Discovered Symbolic Formulas",
    ]
    formulas = s.get("self_discovered_formulas") or []
    if formulas:
        for f in formulas:
            lines.append(f"- `{f.get('subject')}`: `{f.get('expression')}`")
    else:
        lines.append("- None recorded in this interval.")

    lines.extend(["", "## Sample Rejected Trial & Error Combinations"])
    rejs = s.get("trial_rejection_samples") or []
    if rejs:
        for r in rejs:
            lines.append(f"- {r}")
    else:
        lines.append("- No invalid trials logged yet.")

    email_info = report.get("email_delivery") or {}
    lines.extend([
        "",
        "## Server Health & Process Footprint",
        f"- **Watchdog Status:** {hp.get('watchdog_status', 'HEALTHY')}",
        f"- **SUTRA Process RSS:** {hp.get('rss_mb', 0)} MB / {hp.get('rss_limit_mb', 480)} MB",
        f"- **Last Latency:** {hp.get('last_latency_ms', 0)} ms | **Thermal:** {hp.get('thermal_c', 35)} C",
        f"- **SMTP Email Delivery:** {email_info.get('status', 'NOT_RUN')} ({email_info.get('message', '')})",
    ])
    return "\n".join(lines) + "\n"
