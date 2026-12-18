"""Background job records and thread helper."""
from __future__ import annotations

import threading
import traceback
from typing import Any, Callable

from .db import get_db
from .utils import dumps, loads, new_id, now_iso


class JobCancelled(RuntimeError):
    pass


class JobContext:
    def __init__(self, job_id: str, project_id: str | None = None):
        self.job_id = job_id
        self.project_id = project_id

    def set(self, *, progress: int | None = None, stage: str | None = None, message: str | None = None) -> None:
        fields: list[str] = ["updated_at=?"]
        values: list[Any] = [now_iso()]
        if progress is not None:
            fields.append("progress=?")
            values.append(max(0, min(100, int(progress))))
        if stage is not None:
            fields.append("stage=?")
            values.append(stage)
        if message is not None:
            fields.append("message=?")
            values.append(message[:500])
        values.append(self.job_id)
        with get_db() as db:
            db.execute(f"UPDATE jobs SET {', '.join(fields)} WHERE id=?", values)

    def log(self, message: str, *, progress: int | None = None, stage: str | None = None) -> None:
        stamp = now_iso()[11:19]
        line = f"[{stamp}] {message}"
        with get_db() as db:
            row = db.execute("SELECT logs, progress, stage FROM jobs WHERE id=?", (self.job_id,)).fetchone()
            if row:
                logs = loads(row["logs"], [])
                logs.append(line)
                logs = logs[-90:]
                new_progress = progress if progress is not None else row["progress"]
                new_stage = stage if stage is not None else row["stage"]
                db.execute(
                    "UPDATE jobs SET logs=?, progress=?, stage=?, message=?, updated_at=? WHERE id=?",
                    (dumps(logs), max(0, min(100, int(new_progress))), new_stage, message[:500], now_iso(), self.job_id),
                )

    def check_cancel(self) -> None:
        with get_db() as db:
            row = db.execute("SELECT cancel_requested FROM jobs WHERE id=?", (self.job_id,)).fetchone()
        if row and int(row["cancel_requested"] or 0) == 1:
            raise JobCancelled("任务已取消")

    def finish(self, result: dict | None = None, message: str = "任务完成") -> None:
        with get_db() as db:
            row = db.execute("SELECT logs FROM jobs WHERE id=?", (self.job_id,)).fetchone()
            logs = loads(row["logs"], []) if row else []
            logs.append(f"[{now_iso()[11:19]}] {message}")
            db.execute(
                "UPDATE jobs SET status='done', progress=100, stage='done', message=?, result=?, logs=?, updated_at=? WHERE id=?",
                (message, dumps(result or {}), dumps(logs[-90:]), now_iso(), self.job_id),
            )

    def fail(self, error: str) -> None:
        with get_db() as db:
            row = db.execute("SELECT logs FROM jobs WHERE id=?", (self.job_id,)).fetchone()
            logs = loads(row["logs"], []) if row else []
            logs.append(f"[{now_iso()[11:19]}] 失败：{error}")
            db.execute(
                "UPDATE jobs SET status='failed', error=?, message=?, logs=?, updated_at=? WHERE id=?",
                (error[:500], error[:500], dumps(logs[-90:]), now_iso(), self.job_id),
            )

    def cancelled(self) -> None:
        with get_db() as db:
            row = db.execute("SELECT logs FROM jobs WHERE id=?", (self.job_id,)).fetchone()
            logs = loads(row["logs"], []) if row else []
            logs.append(f"[{now_iso()[11:19]}] 任务已取消，已生成的中间结果仍会保留")
            db.execute(
                "UPDATE jobs SET status='cancelled', message='任务已取消', logs=?, updated_at=? WHERE id=?",
                (dumps(logs[-90:]), now_iso(), self.job_id),
            )


def create_job(db, job_type: str, project_id: str | None = None, message: str = "排队中") -> str:
    job_id = new_id("job")
    now = now_iso()
    db.execute(
        "INSERT INTO jobs(id, type, project_id, status, progress, stage, message, result, logs, error, cancel_requested, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (job_id, job_type, project_id, "queued", 0, "queued", message, "{}", "[]", "", 0, now, now),
    )
    return job_id


def get_job(db, job_id: str) -> dict | None:
    row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        return None
    job = dict(row)
    job["result"] = loads(job.get("result"), {})
    job["logs"] = loads(job.get("logs"), [])
    job["cancel_requested"] = bool(job.get("cancel_requested"))
    return job


def mark_running(db, job_id: str, stage: str = "running", message: str = "开始执行") -> None:
    db.execute(
        "UPDATE jobs SET status='running', stage=?, message=?, updated_at=? WHERE id=?",
        (stage, message, now_iso(), job_id),
    )


def start_job_thread(target: Callable[..., Any], ctx: JobContext, *args: Any, **kwargs: Any) -> None:
    """Run target(ctx, *args, **kwargs) in a daemon thread and translate outcomes."""
    def runner() -> None:
        try:
            result = target(ctx, *args, **kwargs)
            # target may have already called finish; only finish if still running.
            with get_db() as db:
                row = db.execute("SELECT status FROM jobs WHERE id=?", (ctx.job_id,)).fetchone()
            if row and row["status"] in ("queued", "running"):
                ctx.finish(result if isinstance(result, dict) else {"result": result})
        except JobCancelled:
            ctx.cancelled()
        except Exception as exc:  # keep job logs readable for users
            traceback.print_exc()
            ctx.fail(str(exc) or exc.__class__.__name__)

    thread = threading.Thread(target=runner, name=f"manhe-{ctx.job_id}", daemon=True)
    thread.start()
