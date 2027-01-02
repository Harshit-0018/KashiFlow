"""Local FastAPI console. Only built web assets and public model results are served."""

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .console import ROOT, snapshot


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision_id: str = Field(max_length=40)
    verdict: Literal["accept", "dismiss", "unverifiable"]
    note: str = Field(default="", max_length=280)


def create_app(db_path=ROOT / "private/reviews.sqlite", dist=ROOT / "web/dist"):
    app = FastAPI(title="KashiFlow", version="1.0", docs_url=None, redoc_url=None)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )
    data = snapshot()
    watch_by_id = {row["decision_id"]: row for row in data["watch"].values()}

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.method == "POST":
            origin = request.headers.get("origin")
            if origin and origin != str(request.base_url).rstrip("/"):
                return JSONResponse(
                    {"detail": "Use the local console"}, status_code=403
                )
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
        )
        return response

    def database():
        db_path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(db_path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS reviews(
            decision_id TEXT PRIMARY KEY, verdict TEXT NOT NULL, note TEXT NOT NULL,
            recorded_at TEXT NOT NULL)""")
        return db

    def find(section, key):
        if key not in data[section]:
            raise HTTPException(404, "No archived record for this selection")
        return data[section][key]

    @app.get("/api/overview")
    def overview():
        return data["overview"]

    @app.get("/api/cascade")
    def cascade():
        return data["cascade"]

    @app.get("/api/forecast")
    def forecast(date: str):
        return find("forecast", date)

    @app.get("/api/replay")
    def replay(at: str):
        return find("replay", at)

    @app.get("/api/watch")
    def watch(at: str, limit: int = Query(1, ge=1, le=1)):
        return find("watch", at)

    @app.get("/api/outcome")
    def outcome(at: str):
        return find("outcome", at)

    @app.get("/api/reviews")
    def history():
        with closing(database()) as db:
            return [
                dict(r) for r in db.execute("SELECT * FROM reviews ORDER BY rowid DESC")
            ]

    @app.post("/api/reviews", status_code=201)
    def log_review(review: Review):
        if review.decision_id not in watch_by_id:
            raise HTTPException(404, "Unknown decision")
        item = review.model_dump()
        item["recorded_at"] = datetime.now(timezone.utc).isoformat()
        try:
            with closing(database()) as db, db:
                db.execute(
                    "INSERT INTO reviews VALUES(:decision_id,:verdict,:note,:recorded_at)",
                    item,
                )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                409, "Already reviewed. Reload to see the saved verdict."
            ) from exc
        return item

    @app.get("/api/reviews/{decision_id}/export")
    def export(decision_id: str):
        with closing(database()) as db:
            row = db.execute(
                "SELECT * FROM reviews WHERE decision_id=?", (decision_id,)
            ).fetchone()
        if not row or decision_id not in watch_by_id:
            raise HTTPException(404, "Review unavailable")
        decision = watch_by_id[decision_id]
        at = decision["at"]
        return JSONResponse(
            dict(
                review=dict(row),
                decision=decision,
                replay=find("replay", at),
                outcome=find("outcome", at),
                places=data["overview"]["places"],
            ),
            headers={
                "Content-Disposition": f'attachment; filename="KashiFlow-{decision_id}.json"'
            },
        )

    if dist and (dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=dist, html=True), name="console")
    return app


if __name__ == "__main__":
    import uvicorn

    if not (ROOT / "web/dist/index.html").is_file():
        raise SystemExit("Run npm --prefix web run build first")
    uvicorn.run(create_app(), host="127.0.0.1", port=8000)
