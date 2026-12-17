"""End-to-end tests: L6 Natural Chat, RAM <75% Conditional Media Scan, 256b Duplicate Blocker, Self-Practice, Evening Report & Port 7860."""
from __future__ import annotations

import base64
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import DATA_DIR, DEFAULT_PORT  # noqa: E402
from app.runtime import SutraCorpRuntime  # noqa: E402


def _make_sample_png_b64(color: tuple[int, int, int], draw_bar: bool = True) -> str:
    img = Image.new("RGB", (96, 64), color)
    if draw_bar:
        d = ImageDraw.Draw(img)
        d.rectangle([16, 16, 80, 48], fill=(255 - color[0], 220, 40))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class TestSutraCorpBackend(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="sutra_corp_test_"))
        self.rt = SutraCorpRuntime(data_dir=self.tmp_dir, start_threads=False)

    def tearDown(self) -> None:
        self.rt.shutdown()
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_1_l6_natural_chat_and_auto_3d(self) -> None:
        self.assertEqual(DEFAULT_PORT, 7860)

        # Natural Hinglish factual lookup -> maps to speed_of_light without rigid underscore key
        code, res = self.rt.handle_chat({"query": "prakash ki gati kitni hai?", "tier": "PRO_ENTERPRISE"})
        self.assertEqual(code, 200)
        self.assertEqual(res["status"], "UNIQUE_VERIFIED")
        self.assertEqual(res["exact_value"], "299792458")
        self.assertEqual(res["unit"], "M_PER_S")
        self.assertIn("speed_of_light", res["dual_path_trace"]["step1_receptor"]["l6_nl_parser"]["concept_hints"])

        # Natural Hinglish arithmetic + Auto-3D formula trigger
        models_before = len(self.rt.vault.auto_3d_models)
        c_math, r_math = self.rt.handle_chat({"query": "19.99 dollar ko 3 se guna karo", "tier": "PRO_ENTERPRISE"})
        self.assertEqual(c_math, 200)
        self.assertEqual(r_math["status"], "UNIQUE_VERIFIED")
        self.assertEqual(r_math["exact_value"], "59.97")
        self.assertEqual(r_math["unit"], "USD")
        self.assertIsNotNone(r_math.get("new_3d_model_id"))
        self.assertEqual(len(self.rt.vault.auto_3d_models), models_before + 1)

        # Natural Hinglish illegal unit addition -> SI8 DIMENSIONAL_ERROR
        _, r_bad = self.rt.handle_chat({"query": "10 kg aur 50 m/s ko jodo", "tier": "PRO_ENTERPRISE"})
        self.assertEqual(r_bad["status"], "DIMENSIONAL_ERROR")

        # Friendly Hindi/Hinglish greetings -> GREETING_FRIENDLY (never UNKNOWN_BOUNDED)
        for greet in ("hi", "hello", "namaste", "kya haal hai"):
            cg, rg = self.rt.handle_chat({"query": greet, "tier": "PRO_ENTERPRISE"})
            self.assertEqual(cg, 200)
            self.assertEqual(rg["status"], "GREETING_FRIENDLY", f"Greeting failed for '{greet}': {rg}")
            self.assertEqual(rg["tokens_used_world_kb"], 0)

        # Built-in Live Asia/Kolkata IST Clock -> UNIQUE_VERIFIED with 0 tokens & 0 external APIs
        c_ist, r_ist = self.rt.handle_chat({"query": "abhi kitne baje hain?", "tier": "PRO_ENTERPRISE", "session_id": "test_sess_1"})
        self.assertEqual(c_ist, 200)
        self.assertEqual(r_ist["status"], "UNIQUE_VERIFIED")
        self.assertEqual(r_ist["dual_path_trace"]["step2_solver"]["details"]["timezone"], "Asia/Kolkata")
        self.assertEqual(r_ist["tokens_used_world_kb"], 0)
        self.assertEqual(r_ist["session_id"], "test_sess_1")

        # True nonsense string -> honest UNKNOWN_BOUNDED even with open-data router enabled
        _, unk = self.rt.handle_chat({"query": "zxqvbnm plkjhgf ytrewq", "tier": "PRO_ENTERPRISE"})
        self.assertEqual(unk["status"], "UNKNOWN_BOUNDED", f"Unexpected match: {unk}")
        self.assertIsNone(unk["exact_value"])

    def test_2_conditional_ram_500mb_media_scan_and_vault_dir(self) -> None:
        self.assertEqual(DATA_DIR.name, "SUTRA_DATA_VAULT")
        img_b64 = _make_sample_png_b64((20, 90, 180))

        # SUTRA Python Process RAM >= 500 MB must safely pause heavy video/image scans!
        _, paused_res = self.rt.handle_media_video({
            "title": "High Process RAM Pause Test",
            "subject": "ram_guard_clip",
            "duration_sec": 2.0,
            "frames": [{"timestamp_s": 0.0, "image_b64": img_b64}],
            "simulate_process_ram_mb": 525.0,
        })
        self.assertEqual(paused_res["status"], "MEDIA_SCAN_PAUSED_RAM_GUARD")
        self.assertTrue(paused_res["paused"])

        # Live SUTRA Process RAM (< 500 MB) allows retention even if OS system RAM is busy
        _, ok_img = self.rt.handle_media_image({
            "title": "Gauge 36.5C Snap",
            "subject": "chassis_sensor_a",
            "image_b64": img_b64,
            "attached_value": 36.5,
            "attached_unit": "KELVIN",
        })
        self.assertEqual(ok_img["status"], "IMAGE_RETAINED_VERIFIED")
        self.assertEqual(ok_img["raw_rgb_bytes_retained"], 0)

        self.rt.shutdown()
        rt2 = SutraCorpRuntime(data_dir=self.tmp_dir, start_threads=False)
        try:
            match = rt2.media.match_visual_probe(img_b64)
            self.assertEqual(match["status"], "VISUAL_MATCH_FOUND")
            self.assertEqual(match["best_match"]["similarity_pct"], 100.0)
        finally:
            self.rt = rt2

    def test_3_duplicate_blocker_public_feeds_self_practice_and_evening_report(self) -> None:
        # 256-bit SimHash Duplicate Blocker rejects exact/near-duplicate facts cleanly
        is_dup, dup_rec = self.rt.vault.check_duplicate_256(
            subject="speed_of_light",
            value="299792458",
            unit="M_PER_S",
            summary="Duplicate check",
        )
        self.assertTrue(is_dup)
        self.assertGreaterEqual(len(self.rt.vault.blocked_duplicates), 1)

        # Public research harvester + Self-Practice Engine
        c_pub, pub_res = self.rt.handle_worker_control({"action": "run_public_research", "tier": "PRO_ENTERPRISE"})
        self.assertEqual(c_pub, 200)
        self.assertEqual(pub_res["status"], "PUBLIC_RESEARCH_DONE")

        c_sp, sp_res = self.rt.handle_worker_control({"action": "run_self_practice", "tier": "PRO_ENTERPRISE"})
        self.assertEqual(c_sp, 200)
        self.assertEqual(sp_res["status"], "SELF_PRACTICE_DONE")
        self.assertIn(sp_res["practice"]["self_practice"]["verdict"], ("FACT_COMMITTED", "DUPLICATE_BLOCKED"))

        # Evening Report summarizes discoveries, formulas, rejections, duplicates, conflicts, media, 3D models & RAM
        eve = self.rt.handle_evening_report_generate(trigger_mode="MANUAL_ON_DEMAND")
        self.assertIn("blocked_duplicates_count", eve["summary"])
        self.assertIn("self_discovered_formulas_count", eve["summary"])
        self.assertIn("trial_rejections_count", eve["summary"])
        self.assertIn("today_new_3d_models_count", eve["summary"])
        self.assertIn("ram_used_pct", eve["summary"]["server_health"])

        # Export JSON & Markdown cleanly
        ct_json, raw_json = self.rt.export_evening_report("json")
        self.assertIn("application/json", ct_json)
        self.assertIn("self_discovered_formulas_count", raw_json)
        ct_md, raw_md = self.rt.export_evening_report("markdown")
        self.assertIn("text/markdown", ct_md)
        self.assertIn("Self-Discovered Symbolic Formulas", raw_md)

    def test_4_cloud_db_sessions_fuzzy_vault_and_80_20_synthesizer(self) -> None:
        # 80/20 cycle populates ScienceHarvester, KnowledgeHarvester, NewsHarvester, Symbolic Formula Synthesizer
        c_cycle, cycle_res = self.rt.handle_worker_control({"action": "run_once", "tier": "PRO_ENTERPRISE"})
        self.assertEqual(c_cycle, 200)
        self.assertEqual(cycle_res["status"], "OK")
        w_names = {w["name"] for w in cycle_res["workers"]["workers"]}
        for expected in (
            "ScienceHarvester",
            "KnowledgeHarvester",
            "NewsHarvester",
            "FormulaHarvester",
            "SelfPracticeEngine",
            "FactAuditor",
            "Model3DSynthesizer",
        ):
            self.assertIn(expected, w_names)

        # Persistent Chat Session saved to Cloud DB & survives Vault wipe/restart via cloud restore
        self.rt.handle_chat({"query": "namaste", "session_id": "persist_s1"})
        sess = self.rt.get_chat_session("persist_s1")
        self.assertIsNotNone(sess)
        self.assertEqual(len(sess["messages"]), 2)

        # Backup Export -> Restore Vault round-trip
        backup = self.rt.export_vault_backup()
        self.assertGreaterEqual(len(backup["nodes"]), 13)
        res_restore = self.rt.restore_vault_backup({"nodes": backup["nodes"][:3]})
        self.assertEqual(res_restore["status"], "RESTORED")

        # Typo fuzzy lookup after admitting H2O node
        self.rt.handle_fact_upsert({"subject": "water_h2o", "value": 18.015, "unit": "COUNT", "source_tier": "VERIFIED_FEED"})
        _, r_h20 = self.rt.handle_chat({"query": "H20 formula", "session_id": "persist_s1"})
        self.assertEqual(r_h20["status"], "UNIQUE_VERIFIED")

    def test_5_router_celsius_watchdog_smtp_and_expanded_research(self) -> None:
        from app.core.open_data_router import extract_clean_topic, is_weather_query
        from app.workers.background_workers import KNOWLEDGE_TOPIC_QUEUE, SCIENCE_TOPIC_QUEUE

        # 1a. Weather word gating & Hinglish stopword stripping
        self.assertFalse(is_weather_query("Delhi kha hai"))
        self.assertFalse(is_weather_query("Torpa kha hai"))
        self.assertTrue(is_weather_query("delhi weather"))
        self.assertTrue(is_weather_query("Torpa temp"))
        self.assertTrue(is_weather_query("Ranchi barish"))
        self.assertEqual(extract_clean_topic("Delhi kha hai"), "Delhi")
        self.assertEqual(extract_clean_topic("Torpa kha hai"), "Torpa")

        # 1b. Weather returns CELSIUS (never KELVIN) & location query does NOT collide with weather_delhi
        def fake_http_json(url: str, timeout: float = 4.5):
            if "geocoding-api.open-meteo.com" in url:
                return {"results": [{"latitude": 28.6139, "longitude": 77.2090, "name": "Delhi", "country": "India"}]}
            if "api.open-meteo.com" in url:
                return {"current": {"temperature_2m": 31.4, "relative_humidity_2m": 44, "wind_speed_10m": 8.2, "weather_code": 1}}
            if url.endswith("/page/summary/Delhi"):
                return {"type": "standard", "title": "Delhi", "extract": "Delhi is a city and national capital territory of India."}
            if url.endswith("/page/summary/Torpa"):
                return {"type": "disambiguation", "title": "Torpa", "extract": "Torpa may refer to several places."}
            if "list=search" in url and "Torpa" in url:
                return {"query": {"search": [{"title": "Torpa, Jharkhand"}]}}
            if "Torpa%2C_Jharkhand" in url or "Torpa,_Jharkhand" in url:
                return {"type": "standard", "title": "Torpa, Jharkhand", "extract": "Torpa is a community development block in Khunti district, Jharkhand, India."}
            return None

        with patch("app.core.open_data_router._http_get_json", side_effect=fake_http_json):
            _, wx = self.rt.handle_chat({"query": "Delhi weather", "tier": "PRO_ENTERPRISE"})
            self.assertEqual(wx["status"], "UNIQUE_VERIFIED")
            self.assertEqual(wx["unit"], "CELSIUS")

            _, delhi_loc = self.rt.handle_chat({"query": "Delhi kha hai", "tier": "PRO_ENTERPRISE"})
            self.assertEqual(delhi_loc["status"], "UNIQUE_VERIFIED")
            self.assertIn("capital territory", delhi_loc["answer_text"])

            _, torpa_loc = self.rt.handle_chat({"query": "Torpa kha hai", "tier": "PRO_ENTERPRISE"})
            self.assertEqual(torpa_loc["status"], "UNIQUE_VERIFIED")
            self.assertIn("Khunti district", torpa_loc["answer_text"])

        # 1c. Watchdog stays HEALTHY with 0 spurious restarts under < 350 MB RAM
        tmp_wd = Path(tempfile.mkdtemp(prefix="sutra_wd_test_"))
        rt_wd = SutraCorpRuntime(data_dir=tmp_wd, start_threads=True)
        try:
            snap1 = rt_wd.watchdog.check_now()
            self.assertEqual(snap1["status"], "HEALTHY")
            self.assertLess(snap1["rss_mb"], 350.0)
            self.assertEqual(snap1["total_auto_restarts"], 0)

            # Even if a worker heartbeat hasn't ticked for 25s (e.g. 24s NewsHarvester cadence), no restart loop
            rt_wd.workers.workers["NewsHarvester"].last_heartbeat -= 25.0
            snap2 = rt_wd.watchdog.check_now()
            self.assertEqual(snap2["total_auto_restarts"], 0)
            self.assertEqual(snap2["status"], "HEALTHY")

            # Explicit crash simulation still recovers properly
            rt_wd.workers.simulate_crash("SelfPracticeEngine")
            snap3 = rt_wd.watchdog.check_now()
            self.assertEqual(snap3["total_auto_restarts"], 1)
        finally:
            rt_wd.shutdown()
            shutil.rmtree(tmp_wd, ignore_errors=True)

        # 2. Evening Report Optional SMTP Email (graceful skip when unset, sends when set)
        with patch.dict(os.environ, {}, clear=True):
            eve_skip = self.rt.handle_evening_report_generate(trigger_mode="MANUAL_ON_DEMAND")
            self.assertFalse(eve_skip["email_delivery"]["sent"])
            self.assertEqual(eve_skip["email_delivery"]["status"], "SKIPPED_MISSING_ENV")

        smtp_env = {
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_PORT": "587",
            "SMTP_USER": "sutra.bot@gmail.com",
            "SMTP_PASS": "app-pass-1234",
            "REPORT_TO_EMAIL": "owner@example.com",
        }
        mock_srv = MagicMock()
        mock_ctx = MagicMock()
        mock_ctx.__enter__.return_value = mock_srv
        mock_ctx.__exit__.return_value = False
        with patch.dict(os.environ, smtp_env, clear=True), patch("app.workers.evening_report.smtplib.SMTP", return_value=mock_ctx) as smtp_cls:
            eve_sent = self.rt.handle_evening_report_generate(trigger_mode="AUTO_18_00_SCHEDULE")
            self.assertTrue(eve_sent["email_delivery"]["sent"])
            self.assertEqual(eve_sent["email_delivery"]["status"], "SENT")
            smtp_cls.assert_called_once_with("smtp.gmail.com", 587, timeout=12.0)
            mock_srv.starttls.assert_called_once()
            mock_srv.login.assert_called_once_with("sutra.bot@gmail.com", "app-pass-1234")
            mock_srv.send_message.assert_called_once()

        # 4. Expanded rotating topic queues + SelfPracticeEngine cross-linking into CSR graph edges
        sci_domains = {e.get("domain") for e in SCIENCE_TOPIC_QUEUE}
        kn_domains = {e.get("domain") for e in KNOWLEDGE_TOPIC_QUEUE}
        self.assertTrue({"Physics", "Chemistry", "Biology", "ComputerScience"}.issubset(sci_domains))
        self.assertTrue({"JharkhandDistrict", "IndianHistory", "Geography"}.issubset(kn_domains))

        self.rt.handle_fact_upsert({"subject": "khunti_jharkhand_elev", "value": 611, "unit": "M", "source_tier": "VERIFIED_FEED", "summary": "Khunti district in Jharkhand plateau"})
        self.rt.handle_fact_upsert({"subject": "ranchi_jharkhand_elev", "value": 651, "unit": "M", "source_tier": "VERIFIED_FEED", "summary": "Ranchi district in Jharkhand plateau"})
        edges_before = self.rt.vault.edge_count
        sp_out = self.rt.workers.run_self_practice_once(tier="PRO_ENTERPRISE")
        self.assertGreater(self.rt.vault.edge_count, edges_before)
        self.assertGreaterEqual(len(sp_out["self_practice"]["cross_links_created"]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
