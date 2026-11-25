import json
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

try:
    from .database import get_connection, hash_password, init_database, verify_password
except ImportError:
    from database import get_connection, hash_password, init_database, verify_password

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434/api/generate")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:3b")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_database()
    yield


app = FastAPI(title="Blog Editorial Local", version="1.0", lifespan=lifespan)


class LoginRequest(BaseModel):
    username: str
    password: str


class ArticleRequest(BaseModel):
    theme: str = Field(min_length=3)
    lines: str = Field(min_length=3)
    title: str | None = None


class ArticleUpdate(BaseModel):
    title: str
    content: str
    summary: str = ""
    tags: list[str] = Field(default_factory=list)
    status: str = "draft"


class CommentRequest(BaseModel):
    article_id: int
    body: str = Field(min_length=2, max_length=2000)
    display_name: str = Field(default="Anónimo", min_length=1, max_length=50)


class ModerationRequest(BaseModel):
    status: str
    reason: str = "Revisión editorial"


def get_user(authorization: str | None = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Se requiere iniciar sesión")
    token = authorization.removeprefix("Bearer ").strip()
    with get_connection() as db:
        row = db.execute("""
            SELECT users.* FROM sessions
            JOIN users ON users.id=sessions.user_id
            WHERE sessions.token=? AND users.status='active'
        """, (token,)).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Sesión no válida")
    return dict(row)


def require_editor(user):
    if user["role"] not in ("admin", "editor"):
        raise HTTPException(status_code=403, detail="Se requiere permiso editorial")


async def ask_ollama(prompt: str) -> dict:
    payload = {"model": OLLAMA_MODEL, "prompt": prompt, "stream": False, "format": "json"}
    try:
        async with httpx.AsyncClient(timeout=90) as client:
            response = await client.post(OLLAMA_URL, json=payload)
            response.raise_for_status()
            text = response.json().get("response", "{}")
            return json.loads(text)
    except (httpx.HTTPError, json.JSONDecodeError, ValueError):
        return {"ok": False, "error": "Ollama no está disponible"}


@app.get("/api/health")
def health():
    return {"status": "ok", "ollama_model": OLLAMA_MODEL}


@app.post("/api/login")
def login(payload: LoginRequest):
    with get_connection() as db:
        user = db.execute("SELECT * FROM users WHERE username=?", (payload.username.strip(),)).fetchone()
        if not user or not verify_password(payload.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Credenciales incorrectas")
        token = secrets.token_urlsafe(32)
        db.execute("INSERT INTO sessions (token,user_id) VALUES (?,?)", (token, user["id"]))
        return {"token": token, "username": user["username"], "role": user["role"]}


@app.post("/api/logout")
def logout(authorization: str | None = Header(default=None)):
    user = get_user(authorization)
    token = authorization.removeprefix("Bearer ").strip()
    with get_connection() as db:
        db.execute("DELETE FROM sessions WHERE token=?", (token,))
    return {"ok": True}


@app.post("/api/articles/generate")
async def generate_article(payload: ArticleRequest, authorization: str | None = Header(default=None)):
    user = get_user(authorization)
    require_editor(user)
    prompt = f"""
Crea un borrador editorial informativo en español. Devuelve únicamente JSON válido.
Tema: {payload.theme}
Ideas iniciales: {payload.lines}
Título sugerido: {payload.title or 'No especificado'}
Claves: tono neutral, sin insultos, sin desinformación, separar hechos de opiniones,
no inventar datos ni atribuir citas. Incluye resumen y etiquetas.
Estructura: {{"title":"...","summary":"...","content":"Markdown completo","tags":["..."]}}
"""
    generated = await ask_ollama(prompt)
    if not generated.get("ok", True):
        raise HTTPException(status_code=503, detail="Ollama no está disponible. Revisa que el servicio esté iniciado.")
    if not all(k in generated for k in ("title", "summary", "content", "tags")):
        raise HTTPException(status_code=502, detail="Ollama devolvió una respuesta incompleta")
    return generated


@app.get("/api/articles")
def list_articles(status: str | None = None):
    query = "SELECT id,title,theme,summary,tags,status,created_at,updated_at FROM articles"
    params = []
    if status:
        query += " WHERE status=?"
        params.append(status)
    query += " ORDER BY updated_at DESC"
    with get_connection() as db:
        rows = db.execute(query, params).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/articles/{article_id}")
def get_article(article_id: int):
    with get_connection() as db:
        row = db.execute("SELECT * FROM articles WHERE id=?", (article_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Artículo no encontrado")
    return dict(row)


@app.post("/api/articles")
def create_article(payload: ArticleRequest, authorization: str | None = Header(default=None)):
    user = get_user(authorization)
    require_editor(user)
    with get_connection() as db:
        cursor = db.execute("""
            INSERT INTO articles (title,theme,content,summary,tags,status,author_id)
            VALUES (?,?,?,?,?,?,?)
        """, (payload.title or payload.theme, payload.theme, payload.lines, "", "[]", "draft", user["id"]))
        article_id = cursor.lastrowid
    return {"id": article_id}


@app.put("/api/articles/{article_id}")
def update_article(article_id: int, payload: ArticleUpdate, authorization: str | None = Header(default=None)):
    user = get_user(authorization)
    require_editor(user)
    if payload.status not in ("draft", "published"):
        raise HTTPException(status_code=400, detail="Estado no válido")
    with get_connection() as db:
        result = db.execute("""
            UPDATE articles SET title=?,content=?,summary=?,tags=?,status=?,updated_at=CURRENT_TIMESTAMP
            WHERE id=?
        """, (payload.title, payload.content, payload.summary, json.dumps(payload.tags, ensure_ascii=False), payload.status, article_id))
        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="Artículo no encontrado")
    return {"ok": True}


@app.post("/api/comments")
async def create_comment(payload: CommentRequest, authorization: str | None = Header(default=None)):
    user = None
    try:
        user = get_user(authorization)
    except HTTPException:
        pass
    prompt = f"""
Analiza el comentario siguiente como política editorial. Devuelve únicamente JSON válido:
{{"category":"respectuoso|critica_constructiva|insulto|racismo|homofobia|xenofobia|amenaza|acoso|spam|otro","severity":0-5,
"decision":"approved|pending|rejected","confidence":0-1,"reason":"explicación breve en español"}}
Permite crítica respetuosa; rechaza o revisa ataques discriminatorios, amenazas, acoso y racismo.
Comentario: {payload.body}
"""
    analysis = await ask_ollama(prompt)
    status = "pending"
    category = "pending"
    severity = 0
    confidence = 0
    reason = "Pendiente de análisis o Ollama no disponible"
    if analysis.get("ok", True) and analysis.get("decision"):
        category = analysis.get("category", "otro")
        severity = max(0, min(5, int(analysis.get("severity", 0))))
        confidence = max(0, min(1, float(analysis.get("confidence", 0))))
        reason = str(analysis.get("reason", ""))
        status = analysis["decision"] if analysis["decision"] in ("approved", "pending", "rejected") else "pending"
        if severity >= 4 and status != "rejected":
            status = "pending"

    with get_connection() as db:
        if not db.execute("SELECT 1 FROM articles WHERE id=?", (payload.article_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Artículo no encontrado")
        cursor = db.execute("""
            INSERT INTO comments (article_id,user_id,display_name,body,status,category,severity,confidence,reason)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (payload.article_id, user["id"] if user else None, payload.display_name,
              payload.body, status, category, severity, confidence, reason))
        comment_id = cursor.lastrowid
    return {"id": comment_id, "status": status, "reason": reason}


@app.get("/api/comments")
def list_comments(status: str | None = None, authorization: str | None = Header(default=None)):
    user = get_user(authorization)
    require_editor(user)
    query = "SELECT * FROM comments"
    params = []
    if status:
        query += " WHERE status=?"
        params.append(status)
    query += " ORDER BY created_at DESC"
    with get_connection() as db:
        rows = db.execute(query, params).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/articles/{article_id}/comments")
def public_comments(article_id: int):
    with get_connection() as db:
        rows = db.execute("""
            SELECT id,display_name,body,created_at FROM comments
            WHERE article_id=? AND status='approved' ORDER BY created_at DESC
        """, (article_id,)).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/comments/{comment_id}/moderate")
def moderate_comment(comment_id: int, payload: ModerationRequest, authorization: str | None = Header(default=None)):
    user = get_user(authorization)
    require_editor(user)
    if payload.status not in ("approved", "pending", "rejected"):
        raise HTTPException(status_code=400, detail="Estado no válido")
    with get_connection() as db:
        comment = db.execute("SELECT * FROM comments WHERE id=?", (comment_id,)).fetchone()
        if not comment:
            raise HTTPException(status_code=404, detail="Comentario no encontrado")
        db.execute("UPDATE comments SET status=? WHERE id=?", (payload.status, comment_id))
        db.execute("""
            INSERT INTO moderation_log (comment_id,actor,previous_status,new_status,reason)
            VALUES (?,?,?,?,?)
        """, (comment_id, user["username"], comment["status"], payload.status, payload.reason))
    return {"ok": True}


@app.get("/")
def root():
    return FileResponse(FRONTEND_DIR / "index.html")


app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
