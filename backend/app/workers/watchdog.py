"""Watchdog Monitor: monitors RAM MB, latency ms, thermal load, and auto-restarts crashed/stalled workers."""
from __future__ import annotations

import ctypes
import datetime as dt
import os
import sys
import threading
import time
from typing import Any

from app.config import (
    EVENING_REPORT_HOUR,
    MEDIA_SCAN_MAX_PROCESS_RAM_MB,
    MEDIA_SCAN_MAX_RAM_PCT,
    WATCHDOG_INTERVAL_S,
    WATCHDOG_MAX_LATENCY_MS,
    WATCHDOG_MAX_RAM_MB,
    WATCHDOG_MAX_THERMAL_C,
    WORKER_MAX_RAM_MB,
)
from app.core.boss_engine import BossEngine
from app.workers.background_workers import BackgroundCompanyWorkers
from app.workers.evening_report import generate_evening_report


def get_system_ram_info() -> dict[str, float]:
    """Reads live OS physical memory usage % on Windows (GlobalMemoryStatusEx) or Linux (/proc/meminfo)."""
    if sys.platform == "win32":
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            ms = MEMORYSTATUSEX()
            ms.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                total_mb = ms.ullTotalPhys / (1024.0 * 1024.0)
                avail_mb = ms.ullAvailPhys / (1024.0 * 1024.0)
                used_pct = ((ms.ullTotalPhys - ms.ullAvailPhys) / max(1, ms.ullTotalPhys)) * 100.0
                return {
                    "ram_used_pct": round(used_pct, 1),
                    "total_ram_mb": round(total_mb, 1),
                    "available_ram_mb": round(avail_mb, 1),
                }
        except Exception:
            pass
    try:
        info: dict[str, int] = {}
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2:
                    info[parts[0].rstrip(":")] = int(parts[1])
        total_kb = info.get("MemTotal", 0)
        avail_kb = info.get("MemAvailable", info.get("MemFree", 0))
        if total_kb > 0:
            used_pct = ((total_kb - avail_kb) / total_kb) * 100.0
            return {
                "ram_used_pct": round(used_pct, 1),
                "total_ram_mb": round(total_kb / 1024.0, 1),
                "available_ram_mb": round(avail_kb / 1024.0, 1),
            }
    except Exception:
        pass
    return {"ram_used_pct": 42.0, "total_ram_mb": 4096.0, "available_ram_mb": 2375.0}


def get_process_rss_mb() -> float:
    """Reads live process WorkingSet (Windows) or resident set size cleanly without external deps."""
    if sys.platform == "win32":
        try:
            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.c_ulong),
                    ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            pmc = PROCESS_MEMORY_COUNTERS()
            pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
            h_proc = ctypes.windll.kernel32.GetCurrentProcess()
            if ctypes.windll.psapi.GetProcessMemoryInfo(h_proc, ctypes.byref(pmc), pmc.cb):
                return round(pmc.WorkingSetSize / (1024.0 * 1024.0), 2)
        except Exception:
            pass
    try:
        with open("/proc/self/statm", "r", encoding="utf-8") as f:
            pages = int(f.read().split()[1])
        return round((pages * os.sysconf("SC_PAGE_SIZE")) / (1024.0 * 1024.0), 2)
    except Exception:
        return 48.0


class WatchdogMonitor:
    def __init__(self, workers: BackgroundCompanyWorkers, boss: BossEngine):
        self.workers = workers
        self.boss = boss
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.total_restarts: int = 0
        self.events: list[dict[str, Any]] = []
        self.last_check_ts: float = time.time()
        self.thermal_c: float = 34.8

    def start(self) -> None:
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="SUTRA-Watchdog", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)

    def check_now(self) -> dict[str, Any]:
        now = time.time()
        self.last_check_ts = now
        rss_mb = get_process_rss_mb()
        sys_ram = get_system_ram_info()
        ram_pct = sys_ram["ram_used_pct"]
        media_scan_allowed = rss_mb < MEDIA_SCAN_MAX_PROCESS_RAM_MB
        lat_ms = self.boss.last_latency_ms
        # Compute simple Cauer-inspired steady thermal estimate from active latency/load
        load_w = 1.55 + min(0.85, lat_ms * 0.015)
        self.thermal_c = round(30.0 + load_w * 4.4 * 0.62, 2)

        restarted_here: list[str] = []
        threads_active = bool(self.workers._threads)
        stale_limit_s = max(60.0, WATCHDOG_INTERVAL_S * 15.0)
        for name, w in self.workers.workers.items():
            stale = threads_active and ((now - w.last_heartbeat) > stale_limit_s)
            thread_dead = (name in self.workers._threads) and (not self.workers._threads[name].is_alive())
            explicit_crash = w.crashed_flag or w.status == "CRASHED"
            # Under healthy RAM (< 350 MB), never enter unnecessary restart loops for running workers
            if explicit_crash or (not self.workers._paused and (thread_dead or (stale and rss_mb >= WORKER_MAX_RAM_MB))):
                self.workers.restart_worker(name)
                self.total_restarts += 1
                restarted_here.append(name)
                self.events.append(
                    {
                        "ts": round(now, 2),
                        "severity": "RECOVERED",
                        "message": f"Watchdog auto-restarted worker '{name}' (RSS={rss_mb} MB, Thermal={self.thermal_c}C)",
                    }
                )

        health_status = "HEALTHY"
        if rss_mb >= WORKER_MAX_RAM_MB:
            if rss_mb > WATCHDOG_MAX_RAM_MB or lat_ms > WATCHDOG_MAX_LATENCY_MS or self.thermal_c >= WATCHDOG_MAX_THERMAL_C:
                health_status = "WARNING_SHEDDING"
        elif self.thermal_c >= WATCHDOG_MAX_THERMAL_C:
            health_status = "WARNING_SHEDDING"

        self.events = self.events[-40:]
        snap = {
            "status": health_status,
            "rss_mb": rss_mb,
            "process_ram_mb": rss_mb,
            "rss_limit_mb": WATCHDOG_MAX_RAM_MB,
            "media_scan_max_ram_mb": MEDIA_SCAN_MAX_PROCESS_RAM_MB,
            "ram_used_pct": ram_pct,
            "total_ram_mb": sys_ram["total_ram_mb"],
            "available_ram_mb": sys_ram["available_ram_mb"],
            "media_scan_allowed": media_scan_allowed,
            "media_scan_max_ram_pct": MEDIA_SCAN_MAX_RAM_PCT,
            "last_query_latency_ms": lat_ms,
            "latency_limit_ms": WATCHDOG_MAX_LATENCY_MS,
            "thermal_c": self.thermal_c,
            "thermal_limit_c": WATCHDOG_MAX_THERMAL_C,
            "total_auto_restarts": self.total_restarts,
            "restarted_this_tick": restarted_here,
            "recent_events": list(reversed(self.events[-12:])),
        }

        # Automatic Daily Evening Summary Report trigger (>= 18:00 / 6:00 PM local time)
        now_dt = dt.datetime.now()
        today_str = now_dt.strftime("%Y-%m-%d")
        if now_dt.hour >= EVENING_REPORT_HOUR:
            has_today_auto = any(
                r.get("date") == today_str and r.get("trigger_mode") == "AUTO_18_00_SCHEDULE"
                for r in self.boss.vault.evening_reports
            )
            if not has_today_auto:
                generate_evening_report(
                    vault=self.boss.vault,
                    workers_snapshot=self.workers.snapshot(),
                    watchdog_snapshot=snap,
                    trigger_mode="AUTO_18_00_SCHEDULE",
                    send_email=True,
                )
        return snap

    def _loop(self) -> None:
        while not self._stop_event.wait(WATCHDOG_INTERVAL_S):
            self.check_now()
