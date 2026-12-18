"""FastAPI entry point for 漫核 MANHE Studio."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import ASPECT_RATIOS, FRONTEND_DIST, MEDIA_DIR, STYLES, ensure_dirs
from .db import get_db, init_db
from .doc_parser import DocumentError, parse_document
from .jobs import JobContext, create_job, get_job, start_job_thread
from .pipeline import (
    _analyze_project,
    create_project,
    dashboard_stats,
    delete_project,
    get_project_public,
    list_projects,
    regenerate_shot_image,
    run_analyze_job,
    run_generate_job,
    run_render_job,
    update_character,
    update_project,
    update_shot,
)
from .providers import (
    PROVIDER_TEMPLATES,
    TEMPLATE_MAP,
    ProviderError,
    check_provider,
    get_active_provider,
    normalize_base_url,
    provider_list_models,
    provider_public,
    save_provider,
    test_and_update_provider,
    update_provider,
)
from .quota_hunter import (
    CATEGORY_LABELS,
    check_all_providers,
    configure_hunter_search,
    get_hunter_search_config,
    get_offer_public,
    list_offers,
    quota_summary,
    run_quota_scan_job,
    seed_quota_offers,
    update_offer_status,
)
from .sample_story import SAMPLE_TEXT_FULL, SAMPLE_TITLE
from .security import decrypt_secret
from .utils import clip_text, loads, new_id, now_iso

APP_VERSION = "1.0.0"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_dirs()
    init_db()
    with get_db() as db:
        seed_quota_offers(db)
    yield


app = FastAPI(title="漫核 MANHE Studio", version=APP_VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

ensure_dirs()
app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

def _truthy(value: object) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _launch_job(job_type: str, project_id: str | None, target, *args, message: str = "排队中") -> str:
    with get_db() as db:
        job_id = create_job(db, job_type, project_id, message)
    ctx = JobContext(job_id, project_id)
    start_job_thread(target, ctx, *args)
    return job_id


def _engine_status(db) -> dict:
    out = {}
    for role in ("text", "image", "tts"):
        active = get_active_provider(db, role)
        if active:
            out[role] = {
                "engine": "provider",
                "name": active.get("name") or "模型服务",
                "model": active.get("model") or "",
                "provider_id": active.get("id"),
                "status_ok": bool(active.get("status_ok")),
                "quota_summary": active.get("quota_summary") or "",
                "fallback": {"text": "本地拆解引擎", "image": "本地漫画预演画面", "tts": "Edge TTS 内置配音"}[role],
            }
        else:
            out[role] = {
                "engine": "local",
                "name": {"text": "本地拆解引擎", "image": "本地漫画预演", "tts": "Edge TTS 内置配音"}[role],
                "model": {"text": "无需 Key · 启发式拆解", "image": "无需 Key · 程序化漫画画面", "tts": "无需 Key · 中文多声线"}[role],
                "status_ok": True,
                "fallback": "",
            }
    return out


# ---------------------------------------------------------------------------
# Meta / dashboard
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health():
    return {"ok": True, "name": "漫核 MANHE Studio", "version": APP_VERSION, "time": now_iso()}


@app.get("/api/meta")
def meta():
    return {
        "app_name": "漫核 MANHE Studio",
        "version": APP_VERSION,
        "styles": STYLES,
        "aspect_ratios": [{"key": k, "width": v[0], "height": v[1]} for k, v in ASPECT_RATIOS.items()],
        "templates": PROVIDER_TEMPLATES,
        "categories": CATEGORY_LABELS,
        "sample": {"title": SAMPLE_TITLE, "chars": len(SAMPLE_TEXT_FULL)},
        "upload_extensions": [".docx", ".doc", ".txt", ".md"],
    }


@app.get("/api/dashboard")
def dashboard():
    with get_db() as db:
        stats = dashboard_stats(db)
        projects = list_projects(db, limit=8)
        summary = quota_summary(db)
        top_offers = list_offers(db)[:3]
        recent_activity = [
            dict(r)
            for r in db.execute(
                "SELECT id, type, project_id, status, progress, stage, message, error, created_at, updated_at FROM jobs ORDER BY created_at DESC LIMIT 5"
            ).fetchall()
        ]
        return {
            "stats": stats,
            "projects": projects,
            "quota": {
                "offers_total": summary["offers_total"],
                "official_total": summary["official_total"],
                "live_total": summary["live_total"],
                "last_run": summary["last_run"],
            },
            "top_offers": top_offers,
            "engine_status": _engine_status(db),
            "recent_activity": recent_activity,
        }


# ---------------------------------------------------------------------------
# Upload / projects
# ---------------------------------------------------------------------------

def _create_project_and_maybe_start(db, *, title, source_type, source_filename, text, style, aspect_ratio, autostart, reanalyze=True) -> dict:
    project_id = create_project(
        db,
        title=title,
        source_type=source_type,
        source_filename=source_filename,
        text=text,
        style=style,
        aspect_ratio=aspect_ratio,
    )
    job_id = None
    if autostart:
        job_id = create_job(db, "generate", project_id, "已接收文档，准备开做")
    # Commit the transaction before launching the worker thread.
    project = get_project_public(db, project_id)
    return {"project": project, "job_id": job_id}


def _after_create_launch(job_id: str | None, project_id: str, reanalyze: bool = True) -> None:
    if job_id:
        ctx = JobContext(job_id, project_id)
        start_job_thread(run_generate_job, ctx, project_id, {"reanalyze": reanalyze, "with_voice": True, "with_render": True})


@app.post("/api/upload")
async def upload_document(
    file: UploadFile = File(...),
    style: str = Form("日漫热血"),
    aspect_ratio: str = Form("9:16"),
    title: str = Form(""),
    autostart: str = Form("0"),
):
    raw = await file.read()
    try:
        parsed = parse_document(file.filename or "manuscript.txt", raw)
    except DocumentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    final_title = clip_text((title or "").strip(), 60) or parsed["title"]
    with get_db() as db:
        bundle = _create_project_and_maybe_start(
            db,
            title=final_title,
            source_type=parsed["source_type"],
            source_filename=parsed["source_filename"],
            text=parsed["text"],
            style=style,
            aspect_ratio=aspect_ratio,
            autostart=_truthy(autostart),
        )
    _after_create_launch(bundle["job_id"], bundle["project"]["id"], reanalyze=True)
    bundle["parsed_meta"] = parsed["meta"]
    return bundle


@app.post("/api/projects")
def create_project_from_text(payload: dict = Body(...)):
    text = (payload.get("text") or "").strip()
    if len(text) < 60:
        raise HTTPException(status_code=400, detail="内容太短（至少需要 60 个字）")
    title = clip_text((payload.get("title") or "").strip(), 60) or "未命名漫剧"
    if len(text) > 800_000:
        raise HTTPException(status_code=400, detail="内容过长，请拆分后上传")
    with get_db() as db:
        bundle = _create_project_and_maybe_start(
            db,
            title=title,
            source_type="txt",
            source_filename="粘贴文本.txt",
            text=text,
            style=payload.get("style") or "日漫热血",
            aspect_ratio=payload.get("aspect_ratio") or "9:16",
            autostart=bool(payload.get("autostart")),
        )
    _after_create_launch(bundle["job_id"], bundle["project"]["id"], reanalyze=True)
    return bundle


@app.post("/api/demo")
def create_demo(payload: dict = Body(default={})):
    with get_db() as db:
        bundle = _create_project_and_maybe_start(
            db,
            title=SAMPLE_TITLE,
            source_type="txt",
            source_filename="示例剧本·纸月亮与霓虹鲸.txt",
            text=SAMPLE_TEXT_FULL,
            style=payload.get("style") or "国风仙侠",
            aspect_ratio=payload.get("aspect_ratio") or "9:16",
            autostart=bool(payload.get("autostart", True)),
        )
    _after_create_launch(bundle["job_id"], bundle["project"]["id"], reanalyze=True)
    return bundle


@app.get("/api/projects")
def projects_list(limit: int = Query(60, ge=1, le=200)):
    with get_db() as db:
        return {"items": list_projects(db, limit=limit)}


@app.get("/api/projects/{project_id}")
def project_detail(project_id: str):
    with get_db() as db:
        project = get_project_public(db, project_id)
        if not project:
            raise HTTPException(status_code=404, detail="项目不存在")
        active_jobs = [
            get_job(db, r["id"])
            for r in db.execute(
                "SELECT id FROM jobs WHERE project_id=? AND status IN ('queued','running') ORDER BY created_at DESC LIMIT 3",
                (project_id,),
            ).fetchall()
        ]
        project["active_jobs"] = [j for j in active_jobs if j]
        latest_jobs = [
            get_job(db, r["id"])
            for r in db.execute("SELECT id FROM jobs WHERE project_id=? ORDER BY created_at DESC LIMIT 1", (project_id,)).fetchall()
        ]
        project["latest_job"] = latest_jobs[0] if latest_jobs else None
        project["engine_status"] = _engine_status(db)
        return project


@app.patch("/api/projects/{project_id}")
def project_update(project_id: str, payload: dict = Body(...)):
    with get_db() as db:
        project = update_project(db, project_id, payload)
        if not project:
            raise HTTPException(status_code=404, detail="项目不存在")
        return project


@app.delete("/api/projects/{project_id}")
def project_delete(project_id: str):
    with get_db() as db:
        if not delete_project(db, project_id):
            raise HTTPException(status_code=404, detail="项目不存在")
        return {"ok": True}


@app.post("/api/projects/{project_id}/analyze")
def project_analyze(project_id: str, payload: dict = Body(default={})):
    with get_db() as db:
        if not db.execute("SELECT id FROM projects WHERE id=?", (project_id,)).fetchone():
            raise HTTPException(status_code=404, detail="项目不存在")
        if payload.get("force_local"):
            # Run synchronously for the deterministic local engine (fast), via thread for consistency.
            job_id = create_job(db, "analyze", project_id, "正在本地拆解剧本")
        else:
            job_id = create_job(db, "analyze", project_id, "正在拆解剧本")
    ctx = JobContext(job_id, project_id)
    if payload.get("force_local"):
        def _target(c: JobContext) -> dict:
            from .db import get_db as _g
            from .jobs import mark_running as _mark
            with _g() as d:
                _mark(d, c.job_id, "analyze", "本地拆解剧本")
                d.execute("UPDATE projects SET status='analyzing', stage='analyze', progress=10, updated_at=? WHERE id=?", (now_iso(), project_id))
            summary = _analyze_project(c.log, project_id, force_local=True)
            with _g() as d:
                d.execute("UPDATE projects SET status='analyzed', stage='analyzed', progress=100, updated_at=? WHERE id=?", (now_iso(), project_id))
            return summary
        start_job_thread(_target, ctx)
    else:
        start_job_thread(run_analyze_job, ctx, project_id)
    return {"job_id": job_id}


@app.post("/api/projects/{project_id}/generate")
def project_generate(project_id: str, payload: dict = Body(default={})):
    with get_db() as db:
        if not db.execute("SELECT id FROM projects WHERE id=?", (project_id,)).fetchone():
            raise HTTPException(status_code=404, detail="项目不存在")
        options = {
            "reanalyze": bool(payload.get("reanalyze", False)),
            "force_images": bool(payload.get("force_images", False)),
            "with_voice": bool(payload.get("with_voice", True)),
            "with_render": bool(payload.get("with_render", True)),
        }
        job_id = create_job(db, "generate", project_id, "等待一键成剧")
    ctx = JobContext(job_id, project_id)
    start_job_thread(run_generate_job, ctx, project_id, options)
    return {"job_id": job_id}


@app.post("/api/episodes/{episode_id}/render")
def episode_render(episode_id: str, payload: dict = Body(default={})):
    with get_db() as db:
        ep = db.execute("SELECT id, project_id FROM episodes WHERE id=?", (episode_id,)).fetchone()
        if not ep:
            raise HTTPException(status_code=404, detail="分集不存在")
        options = {"with_voice": bool(payload.get("with_voice", True)), "force_images": bool(payload.get("force_images", False))}
        job_id = create_job(db, "render", ep["project_id"], "等待重新出片")
    ctx = JobContext(job_id, ep["project_id"])
    start_job_thread(run_render_job, ctx, episode_id, options)
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def job_detail(job_id: str):
    with get_db() as db:
        job = get_job(db, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="任务不存在")
        return job


@app.post("/api/jobs/{job_id}/cancel")
def job_cancel(job_id: str):
    with get_db() as db:
        row = db.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="任务不存在")
        if row["status"] in ("queued", "running"):
            db.execute("UPDATE jobs SET cancel_requested=1, updated_at=? WHERE id=?", (now_iso(), job_id))
        job = get_job(db, job_id)
        return job


# ---------------------------------------------------------------------------
# Shots / characters
# ---------------------------------------------------------------------------

@app.post("/api/shots/{shot_id}/regenerate-image")
def shot_regenerate_image(shot_id: str):
    try:
        with get_db() as db:
            return regenerate_shot_image(db, shot_id)
    except ProviderError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"重新生成画面失败：{exc}") from exc


@app.patch("/api/shots/{shot_id}")
def shot_update(shot_id: str, payload: dict = Body(...)):
    with get_db() as db:
        shot = update_shot(db, shot_id, payload)
        if not shot:
            raise HTTPException(status_code=404, detail="分镜不存在")
        return shot


@app.patch("/api/characters/{character_id}")
def character_update(character_id: str, payload: dict = Body(...)):
    with get_db() as db:
        char = update_character(db, character_id, payload)
        if not char:
            raise HTTPException(status_code=404, detail="角色不存在")
        return char


# ---------------------------------------------------------------------------
# Providers / models / quota checks
# ---------------------------------------------------------------------------

def _providers_payload(db) -> dict:
    rows = db.execute("SELECT * FROM providers ORDER BY priority ASC, created_at ASC").fetchall()
    items = [provider_public(r) for r in rows]
    active = {}
    for role in ("text", "image", "tts"):
        act = get_active_provider(db, role)
        active[role] = act["id"] if act else None
    return {"items": items, "active": active}


@app.get("/api/providers/templates")
def provider_templates():
    return {"items": PROVIDER_TEMPLATES}


@app.get("/api/providers")
def providers_list():
    with get_db() as db:
        return _providers_payload(db)


@app.post("/api/providers")
def provider_create(payload: dict = Body(...)):
    try:
        with get_db() as db:
            public = save_provider(db, payload)
            test_result = None
            if payload.get("test", True):
                test_result = test_and_update_provider(db, public["id"])
            row = db.execute("SELECT * FROM providers WHERE id=?", (public["id"],)).fetchone()
            return {"provider": provider_public(row), "test": test_result, "active": _providers_payload(db)["active"]}
    except ProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.patch("/api/providers/{provider_id}")
def provider_update(provider_id: str, payload: dict = Body(...)):
    try:
        with get_db() as db:
            public = update_provider(db, provider_id, payload)
            test_result = None
            if payload.get("retest"):
                test_result = test_and_update_provider(db, provider_id)
            row = db.execute("SELECT * FROM providers WHERE id=?", (provider_id,)).fetchone()
            return {"provider": provider_public(row), "test": test_result, "active": _providers_payload(db)["active"]}
    except ProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/providers/{provider_id}")
def provider_delete(provider_id: str):
    with get_db() as db:
        row = db.execute("SELECT id FROM providers WHERE id=?", (provider_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="服务商不存在")
        db.execute("DELETE FROM providers WHERE id=?", (provider_id,))
        return {"ok": True, "active": _providers_payload(db)["active"]}


@app.post("/api/providers/{provider_id}/test")
def provider_test(provider_id: str):
    try:
        with get_db() as db:
            result = test_and_update_provider(db, provider_id)
            row = db.execute("SELECT * FROM providers WHERE id=?", (provider_id,)).fetchone()
            return {"result": result, "provider": provider_public(row)}
    except ProviderError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/providers/models")
def provider_models(payload: dict = Body(...)):
    try:
        base_url = payload.get("base_url") or ""
        api_key = (payload.get("api_key") or "").strip()
        provider_id = payload.get("provider_id")
        with get_db() as db:
            if provider_id and not api_key:
                row = db.execute("SELECT * FROM providers WHERE id=?", (provider_id,)).fetchone()
                if row:
                    api_key = decrypt_secret(row["api_key_enc"])
                    base_url = base_url or row["base_url"]
        models = provider_list_models(base_url, api_key)
        return {"models": models[:250], "count": len(models)}
    except ProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/quota/check")
def quota_check_all():
    with get_db() as db:
        results = check_all_providers(db)
        return {"results": results, "providers": _providers_payload(db)}


# ---------------------------------------------------------------------------
# Quota Hunter
# ---------------------------------------------------------------------------

@app.get("/api/quota/offers")
def quota_offers(
    category: str | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
):
    with get_db() as db:
        offers = list_offers(db, category=category, status=status, q=q)
        summary = quota_summary(db)
        return {"items": offers, "summary": summary}


@app.patch("/api/quota/offers/{offer_id}")
def quota_offer_update(offer_id: str, payload: dict = Body(...)):
    try:
        with get_db() as db:
            offer = update_offer_status(db, offer_id, payload.get("status") or "new")
            if not offer:
                raise HTTPException(status_code=404, detail="额度线索不存在")
            return offer
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/quota/scan")
def quota_scan(payload: dict = Body(default={})):
    with get_db() as db:
        job_id = create_job(db, "quota_scan", None, "额度猎手准备出发")
    ctx = JobContext(job_id, None)
    start_job_thread(run_quota_scan_job, ctx, payload)
    return {"job_id": job_id}


@app.get("/api/quota/summary")
def quota_summary_endpoint():
    with get_db() as db:
        return quota_summary(db)


@app.get("/api/quota/latest")
def quota_latest():
    with get_db() as db:
        row = db.execute("SELECT * FROM quota_runs ORDER BY started_at DESC LIMIT 1").fetchone()
        if not row:
            return {"run": None}
        run = dict(row)
        run["stats"] = loads(run.get("stats"), {})
        run["logs"] = loads(run.get("logs"), [])
        return {"run": run}


@app.get("/api/hunter/search-config")
def hunter_search_config_get():
    with get_db() as db:
        return get_hunter_search_config(db)


@app.put("/api/hunter/search-config")
def hunter_search_config_put(payload: dict = Body(...)):
    with get_db() as db:
        cfg = configure_hunter_search(db, payload.get("engine") or "builtin", payload.get("api_key") or "")
        return cfg


# ---------------------------------------------------------------------------
# Frontend static hosting
# ---------------------------------------------------------------------------

if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/") or full_path.startswith("media/"):
        raise HTTPException(status_code=404, detail="Not found")
    dist = FRONTEND_DIST
    index = dist / "index.html"
    if index.exists():
        candidate = (dist / full_path).resolve()
        try:
            candidate.relative_to(dist.resolve())
            if full_path and candidate.is_file():
                return FileResponse(candidate)
        except Exception:
            pass
        return FileResponse(index)
    return JSONResponse(
        {
            "app": "漫核 MANHE Studio",
            "message": "后端已启动，但前端尚未构建。请在 frontend 目录执行 npm install && npm run build，或使用 npm run dev 进行开发。",
            "api_health": "/api/health",
            "docs": "/docs",
        }
    )
