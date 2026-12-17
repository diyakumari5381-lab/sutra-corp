"""FastAPI application exposing all 100% offline SUTRA-Corp REST endpoints and static frontend bundle."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.models import (
    ChatSessionCreateRequest,
    FactUpsertRequest,
    MediaImageUploadRequest,
    MediaQueryMatchRequest,
    MediaVideoFramesRequest,
    Model3DGenerateRequest,
    QueryRequest,
    RollbackRequest,
    SplitUpdateRequest,
    TierSwitchRequest,
    VaultRestoreRequest,
    WorkerControlRequest,
)
from app.runtime import SutraCorpRuntime

runtime: SutraCorpRuntime | None = None


def get_runtime() -> SutraCorpRuntime:
    global runtime
    if runtime is None:
        runtime = SutraCorpRuntime(start_threads=True)
    return runtime


@asynccontextmanager
async def lifespan(_app: FastAPI):
    rt = get_runtime()
    try:
        yield
    finally:
        rt.shutdown()


app = FastAPI(
    title="SUTRA-Corp 100% Offline Neuro-Symbolic API",
    version="2.0.0",
    description="Zero External API SUTRA-10M + PRANA-M engine with Image/Video Retention, Self-Practice & Evening Reports",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    rt = get_runtime()
    wd = rt.watchdog.check_now()
    return {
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
    }


@app.post("/api/chat")
def chat_query(req: QueryRequest):
    rt = get_runtime()
    code, body = rt.handle_chat(req.model_dump())
    return JSONResponse(status_code=code, content=body)


@app.get("/api/chat/sessions")
def chat_sessions_list():
    rt = get_runtime()
    return {"sessions": rt.list_chat_sessions()}


@app.post("/api/chat/sessions")
def chat_session_create(req: ChatSessionCreateRequest):
    rt = get_runtime()
    return rt.create_chat_session(title=req.title, session_id=req.session_id)


@app.get("/api/chat/sessions/{session_id}")
def chat_session_detail(session_id: str):
    rt = get_runtime()
    sess = rt.get_chat_session(session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail="Chat session not found")
    return sess


@app.delete("/api/chat/sessions/{session_id}")
def chat_session_delete(session_id: str):
    rt = get_runtime()
    rt.delete_chat_session(session_id)
    return {"deleted": True, "session_id": session_id}


@app.get("/api/vault")
def vault_snapshot():
    rt = get_runtime()
    return rt.vault.get_snapshot()


@app.get("/api/vault/export")
def vault_export():
    rt = get_runtime()
    return rt.export_vault_backup()


@app.post("/api/vault/restore")
def vault_restore(req: VaultRestoreRequest):
    rt = get_runtime()
    return rt.restore_vault_backup(req.model_dump())


@app.post("/api/vault/fact")
def vault_upsert_fact(req: FactUpsertRequest):
    rt = get_runtime()
    code, body = rt.handle_fact_upsert(req.model_dump())
    return JSONResponse(status_code=code, content=body)


@app.post("/api/vault/split-update")
def vault_split_update(req: SplitUpdateRequest):
    rt = get_runtime()
    try:
        rep = rt.vault.split_persist.apply_update(
            node_id=req.node_id,
            delta_lsb=req.delta_lsb,
            burst_count=req.burst_count,
            simulated_hz=req.simulated_hz,
        )
    except IndexError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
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
    }


@app.post("/api/vault/rollback")
def vault_rollback(req: RollbackRequest):
    rt = get_runtime()
    reverted = rt.vault.rollback_last(steps=req.steps)
    return {"reverted_count": len(reverted), "reverted": reverted, "node_count": rt.vault.node_count}


@app.get("/api/media")
def media_list():
    rt = get_runtime()
    with rt.vault.lock:
        items = list(reversed(rt.vault.media_retained))
    return {"count": len(items), "items": items}


@app.post("/api/media/image")
def media_upload_image(req: MediaImageUploadRequest):
    rt = get_runtime()
    code, body = rt.handle_media_image(req.model_dump())
    return JSONResponse(status_code=code, content=body)


@app.post("/api/media/video")
def media_upload_video(req: MediaVideoFramesRequest):
    rt = get_runtime()
    code, body = rt.handle_media_video(req.model_dump())
    return JSONResponse(status_code=code, content=body)


@app.post("/api/media/match")
def media_match_probe(req: MediaQueryMatchRequest):
    rt = get_runtime()
    return rt.media.match_visual_probe(req.image_b64)


@app.get("/api/workers")
def workers_status():
    rt = get_runtime()
    return {
        "workers": rt.workers.snapshot(),
        "watchdog": rt.watchdog.check_now(),
    }


@app.post("/api/workers/control")
def workers_control(req: WorkerControlRequest):
    rt = get_runtime()
    code, body = rt.handle_worker_control(req.model_dump())
    return JSONResponse(status_code=code, content=body)


@app.get("/api/reports/evening")
def evening_reports_list():
    rt = get_runtime()
    return rt.get_evening_reports()


@app.post("/api/reports/evening/generate")
def evening_report_generate():
    rt = get_runtime()
    return rt.handle_evening_report_generate(trigger_mode="MANUAL_ON_DEMAND")


@app.get("/api/reports/evening/export")
def evening_report_export(format: str = Query(default="json")):  # noqa: A002
    rt = get_runtime()
    ctype, content = rt.export_evening_report(fmt=format)
    ext = "md" if format.lower() in ("md", "markdown") else "json"
    return Response(
        content=content,
        media_type=ctype,
        headers={"Content-Disposition": f'attachment; filename="sutra_evening_report.{ext}"'},
    )


@app.get("/api/models3d")
def list_3d_models():
    rt = get_runtime()
    return {"models": list(reversed(rt.vault.auto_3d_models))}


@app.post("/api/models3d/generate")
def generate_3d_model(req: Model3DGenerateRequest):
    rt = get_runtime()
    bp = rt.auto_3d.generate_blueprint(
        title=req.title,
        expression=req.expression,
        tier=req.tier,
    )
    rt.auto_3d.save_to_vault(rt.vault, bp)
    return bp


@app.get("/api/tiers")
def get_tiers():
    rt = get_runtime()
    return rt.tiers.snapshot()


@app.post("/api/tiers")
def set_tier(req: TierSwitchRequest):
    rt = get_runtime()
    spec = rt.tiers.set_tier(req.tier)
    return {"active_tier": spec.name, "display_name": spec.display_name, **rt.tiers.snapshot()}


_STATIC_OUT = Path(__file__).resolve().parents[2] / "frontend" / "out"
if _STATIC_OUT.exists():
    app.mount("/", StaticFiles(directory=str(_STATIC_OUT), html=True), name="frontend")
