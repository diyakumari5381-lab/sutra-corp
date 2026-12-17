"""Entrypoint for 100% Offline SUTRA-Corp Backend (FastAPI/Uvicorn, Flask/Werkzeug WSGI, or stdlib HTTP)."""
from __future__ import annotations

import json
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from app.config import DEFAULT_HOST, DEFAULT_PORT
from app.runtime import SutraCorpRuntime


def _run_werkzeug_wsgi(host: str, port: int) -> None:
    """Multi-threaded HTTP/1.1 fallback using Flask/Werkzeug (no socket reset issues on large JS files)."""
    from flask import Flask, jsonify, request, send_from_directory

    rt = SutraCorpRuntime(start_threads=True)
    static_dir = Path(__file__).resolve().parents[2] / "frontend" / "out"
    flask_app = Flask(__name__, static_folder=None)

    @flask_app.before_request
    def _preflight():
        if request.method == "OPTIONS":
            return ("", 204)

    @flask_app.after_request
    def _cors(resp):
        resp.headers["Access-Control-Allow-Origin"] = "*"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
        return resp

    @flask_app.get("/api/health")
    def _health():
        wd = rt.watchdog.check_now()
        return jsonify({
            "service": "SUTRA-Corp",
            "status": wd["status"],
            "data_dir": str(rt.vault.data_dir),
            "cloud_db": rt.vault.cloud_db.stats(),
            "nodes": rt.vault.node_count,
            "edges": rt.vault.edge_count,
            "retained_media": len(rt.vault.media_retained),
            "blocked_duplicates": len(rt.vault.blocked_duplicates),
            "evening_reports": len(rt.vault.evening_reports),
            "zero_external_api_lock": True,
            "process_ram_mb": wd["rss_mb"],
            "media_scan_max_ram_mb": wd["media_scan_max_ram_mb"],
            "ram_used_pct": wd["ram_used_pct"],
            "media_scan_allowed": wd["media_scan_allowed"],
            "active_tier": rt.tiers.active_tier,
            "watchdog": wd,
        })

    @flask_app.post("/api/chat")
    def _chat():
        c, res = rt.handle_chat(request.get_json(force=True, silent=True) or {})
        return jsonify(res), c

    @flask_app.get("/api/chat/sessions")
    def _chat_sessions_list():
        return jsonify({"sessions": rt.list_chat_sessions()})

    @flask_app.post("/api/chat/sessions")
    def _chat_sessions_create():
        body = request.get_json(force=True, silent=True) or {}
        return jsonify(rt.create_chat_session(title=str(body.get("title", "New Chat")), session_id=body.get("session_id")))

    @flask_app.get("/api/chat/sessions/<session_id>")
    def _chat_session_get(session_id: str):
        sess = rt.get_chat_session(session_id)
        if sess is None:
            return jsonify({"error": "Not found"}), 404
        return jsonify(sess)

    @flask_app.delete("/api/chat/sessions/<session_id>")
    def _chat_session_del(session_id: str):
        rt.delete_chat_session(session_id)
        return jsonify({"deleted": True, "session_id": session_id})

    @flask_app.get("/api/vault")
    def _vault():
        return jsonify(rt.vault.get_snapshot())

    @flask_app.get("/api/vault/export")
    def _vault_export():
        return jsonify(rt.export_vault_backup())

    @flask_app.post("/api/vault/restore")
    def _vault_restore():
        body = request.get_json(force=True, silent=True) or {}
        return jsonify(rt.restore_vault_backup(body))

    @flask_app.post("/api/vault/fact")
    def _vault_fact():
        c, res = rt.handle_fact_upsert(request.get_json(force=True, silent=True) or {})
        return jsonify(res), c

    @flask_app.post("/api/vault/split-update")
    def _split():
        body = request.get_json(force=True, silent=True) or {}
        rep = rt.vault.split_persist.apply_update(
            node_id=int(body["node_id"]),
            delta_lsb=int(body["delta_lsb"]),
            burst_count=int(body.get("burst_count", 1)),
            simulated_hz=float(body.get("simulated_hz", 1000.0)),
        )
        return jsonify({
            "node_id": rep.node_id,
            "accepted_delta": rep.accepted_delta,
            "bypassed_via_rate_limit": rep.bypassed_via_rate_limit,
            "lsb_before": rep.lsb_before,
            "lsb_after": rep.lsb_after,
            "msb_before": rep.msb_before,
            "msb_after": rep.msb_after,
            "carry_events": rep.carry_events,
            "nv_writes": rep.nv_writes,
            "combined_23b_value": rep.combined_23b_value,
            "bypass_ratio": round(rep.bypass_ratio, 4),
        })

    @flask_app.post("/api/vault/rollback")
    def _rollback():
        body = request.get_json(force=True, silent=True) or {}
        rev = rt.vault.rollback_last(steps=int(body.get("steps", 1)))
        return jsonify({"reverted_count": len(rev), "reverted": rev, "node_count": rt.vault.node_count})

    @flask_app.get("/api/media")
    def _media_list():
        with rt.vault.lock:
            items = list(reversed(rt.vault.media_retained))
        return jsonify({"count": len(items), "items": items})

    @flask_app.post("/api/media/image")
    def _media_image():
        c, res = rt.handle_media_image(request.get_json(force=True, silent=True) or {})
        return jsonify(res), c

    @flask_app.post("/api/media/video")
    def _media_video():
        c, res = rt.handle_media_video(request.get_json(force=True, silent=True) or {})
        return jsonify(res), c

    @flask_app.post("/api/media/match")
    def _media_match():
        body = request.get_json(force=True, silent=True) or {}
        return jsonify(rt.media.match_visual_probe(str(body["image_b64"])))

    @flask_app.get("/api/workers")
    def _workers():
        return jsonify({"workers": rt.workers.snapshot(), "watchdog": rt.watchdog.check_now()})

    @flask_app.post("/api/workers/control")
    def _workers_ctrl():
        c, res = rt.handle_worker_control(request.get_json(force=True, silent=True) or {})
        return jsonify(res), c

    @flask_app.get("/api/reports/evening")
    def _evening_get():
        return jsonify(rt.get_evening_reports())

    @flask_app.post("/api/reports/evening/generate")
    def _evening_gen():
        return jsonify(rt.handle_evening_report_generate(trigger_mode="MANUAL_ON_DEMAND"))

    @flask_app.get("/api/reports/evening/export")
    def _evening_export():
        from flask import Response
        fmt = request.args.get("format", "json")
        ctype, content = rt.export_evening_report(fmt=fmt)
        ext = "md" if fmt.lower() in ("md", "markdown") else "json"
        return Response(content, mimetype=ctype, headers={"Content-Disposition": f'attachment; filename="sutra_evening_report.{ext}"'})

    @flask_app.get("/api/models3d")
    def _models3d():
        return jsonify({"models": list(reversed(rt.vault.auto_3d_models))})

    @flask_app.post("/api/models3d/generate")
    def _gen3d():
        body = request.get_json(force=True, silent=True) or {}
        bp = rt.auto_3d.generate_blueprint(
            title=str(body["title"]),
            expression=str(body["expression"]),
            tier=str(body.get("tier", "PRO_ENTERPRISE")),
        )
        rt.auto_3d.save_to_vault(rt.vault, bp)
        return jsonify(bp)

    @flask_app.get("/api/tiers")
    def _tiers_get():
        return jsonify(rt.tiers.snapshot())

    @flask_app.post("/api/tiers")
    def _tiers_set():
        body = request.get_json(force=True, silent=True) or {}
        spec = rt.tiers.set_tier(str(body["tier"]))
        return jsonify({"active_tier": spec.name, "display_name": spec.display_name, **rt.tiers.snapshot()})

    @flask_app.get("/")
    @flask_app.get("/<path:filename>")
    def _static(filename: str = "index.html"):
        if not static_dir.exists():
            return jsonify({"error": "Frontend bundle not built"}), 404
        rel = filename or "index.html"
        target = (static_dir / rel).resolve()
        if target.is_dir():
            rel = f"{rel.rstrip('/')}/index.html"
        return send_from_directory(str(static_dir), rel)

    print(f"SUTRA-Corp WSGI server listening on http://{host}:{port}")
    try:
        from werkzeug.serving import make_server
        srv = make_server(host, port, flask_app, threaded=True)
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        rt.shutdown()


def _run_stdlib_fallback(host: str, port: int) -> None:
    rt = SutraCorpRuntime(start_threads=True)
    static_dir = Path(__file__).resolve().parents[2] / "frontend" / "out"

    class ReusableServer(ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True
        request_queue_size = 64

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            pass

        def _send_json(self, code: int, obj: dict) -> None:
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Connection", "close")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.close_connection = True
            self.wfile.write(raw)

        def _read_json(self) -> dict:
            n = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(n) if n > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path == "/api/health":
                wd = rt.watchdog.check_now()
                self._send_json(200, {
                    "service": "SUTRA-Corp",
                    "status": wd["status"],
                    "data_dir": str(rt.vault.data_dir),
                    "nodes": rt.vault.node_count,
                    "edges": rt.vault.edge_count,
                    "retained_media": len(rt.vault.media_retained),
                    "blocked_duplicates": len(rt.vault.blocked_duplicates),
                    "evening_reports": len(rt.vault.evening_reports),
                    "zero_external_api_lock": True,
                    "process_ram_mb": wd["rss_mb"],
                    "media_scan_max_ram_mb": wd["media_scan_max_ram_mb"],
                    "ram_used_pct": wd["ram_used_pct"],
                    "media_scan_allowed": wd["media_scan_allowed"],
                    "active_tier": rt.tiers.active_tier,
                    "watchdog": wd,
                })
                return
            if path == "/api/vault":
                self._send_json(200, rt.vault.get_snapshot())
                return
            if path == "/api/media":
                with rt.vault.lock:
                    items = list(reversed(rt.vault.media_retained))
                self._send_json(200, {"count": len(items), "items": items})
                return
            if path == "/api/workers":
                self._send_json(200, {"workers": rt.workers.snapshot(), "watchdog": rt.watchdog.check_now()})
                return
            if path == "/api/reports/evening":
                self._send_json(200, rt.get_evening_reports())
                return
            if path == "/api/models3d":
                self._send_json(200, {"models": list(reversed(rt.vault.auto_3d_models))})
                return
            if path == "/api/tiers":
                self._send_json(200, rt.tiers.snapshot())
                return

            if static_dir.exists():
                rel = "index.html" if path in ("", "/") else path.lstrip("/")
                fpath = (static_dir / rel).resolve()
                if fpath.is_dir():
                    fpath = fpath / "index.html"
                if fpath.exists() and str(fpath).startswith(str(static_dir.resolve())):
                    ctype, _ = mimetypes.guess_type(str(fpath))
                    data = fpath.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", ctype or "application/octet-stream")
                    self.send_header("Connection", "close")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.close_connection = True
                    self.wfile.write(data)
                    return

            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            body = self._read_json()
            if path == "/api/chat":
                c, res = rt.handle_chat(body)
                self._send_json(c, res)
            elif path == "/api/vault/fact":
                c, res = rt.handle_fact_upsert(body)
                self._send_json(c, res)
            elif path == "/api/vault/split-update":
                rep = rt.vault.split_persist.apply_update(
                    node_id=int(body["node_id"]),
                    delta_lsb=int(body["delta_lsb"]),
                    burst_count=int(body.get("burst_count", 1)),
                    simulated_hz=float(body.get("simulated_hz", 1000.0)),
                )
                self._send_json(200, {
                    "node_id": rep.node_id,
                    "accepted_delta": rep.accepted_delta,
                    "bypassed_via_rate_limit": rep.bypassed_via_rate_limit,
                    "lsb_before": rep.lsb_before,
                    "lsb_after": rep.lsb_after,
                    "msb_before": rep.msb_before,
                    "msb_after": rep.msb_after,
                    "carry_events": rep.carry_events,
                    "nv_writes": rep.nv_writes,
                    "combined_23b_value": rep.combined_23b_value,
                    "bypass_ratio": round(rep.bypass_ratio, 4),
                })
            elif path == "/api/vault/rollback":
                rev = rt.vault.rollback_last(steps=int(body.get("steps", 1)))
                self._send_json(200, {"reverted_count": len(rev), "reverted": rev, "node_count": rt.vault.node_count})
            elif path == "/api/media/image":
                c, res = rt.handle_media_image(body)
                self._send_json(c, res)
            elif path == "/api/media/video":
                c, res = rt.handle_media_video(body)
                self._send_json(c, res)
            elif path == "/api/media/match":
                self._send_json(200, rt.media.match_visual_probe(str(body["image_b64"])))
            elif path == "/api/workers/control":
                c, res = rt.handle_worker_control(body)
                self._send_json(c, res)
            elif path == "/api/reports/evening/generate":
                self._send_json(200, rt.handle_evening_report_generate(trigger_mode="MANUAL_ON_DEMAND"))
            elif path == "/api/models3d/generate":
                bp = rt.auto_3d.generate_blueprint(
                    title=str(body["title"]),
                    expression=str(body["expression"]),
                    tier=str(body.get("tier", "PRO_ENTERPRISE")),
                )
                rt.auto_3d.save_to_vault(rt.vault, bp)
                self._send_json(200, bp)
            elif path == "/api/tiers":
                spec = rt.tiers.set_tier(str(body["tier"]))
                self._send_json(200, {"active_tier": spec.name, "display_name": spec.display_name, **rt.tiers.snapshot()})
            else:
                self._send_json(404, {"error": "Not found"})

    srv = ReusableServer((host, port), Handler)
    print(f"SUTRA-Corp HTTP server listening on http://{host}:{port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        rt.shutdown()


def main() -> None:
    host = os.environ.get("SUTRA_HOST", DEFAULT_HOST)
    port = int(os.environ.get("PORT") or os.environ.get("SUTRA_PORT") or str(DEFAULT_PORT))
    try:
        import uvicorn  # noqa: F401
        import fastapi  # noqa: F401
        uvicorn.run("app.api:app", host=host, port=port, log_level="info")
    except ImportError:
        try:
            import flask  # noqa: F401
            _run_werkzeug_wsgi(host, port)
        except ImportError:
            print("FastAPI/Flask not installed; starting built-in stdlib HTTP server.")
            _run_stdlib_fallback(host, port)


if __name__ == "__main__":
    main()
