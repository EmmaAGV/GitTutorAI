"""Local web interface with account-scoped LangGraph conversations."""

import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from threading import Lock
from uuid import UUID, uuid4

from flask import Flask, g, jsonify, render_template, request, session
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
CLOUD = bool(os.getenv("DATABASE_URL"))
if CLOUD:
    import cloud
    import psycopg
    duplicate = psycopg.errors.UniqueViolation
else:
    from langchain_qdrant import QdrantVectorStore
    from langgraph.checkpoint.sqlite import SqliteSaver
    duplicate = sqlite3.IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from tutor import COLLECTION, ROOT, build_agent, embedding_model, open_index


data_dir = ROOT / "data"
data_dir.mkdir(exist_ok=True)
app = Flask(__name__)
secret_path = data_dir / "session.key"
secret = os.getenv("GITTUTOR_SECRET_KEY")
if not secret:
    try:
        with secret_path.open("x", encoding="utf-8") as file:
            file.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    secret = secret_path.read_text(encoding="utf-8")
app.config.update(
    SECRET_KEY=secret,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("GITTUTOR_SECURE_COOKIE") == "1",
    MAX_CONTENT_LENGTH=32 * 1024,
)
agent_lock = Lock()


def db():
    if "db" not in g:
        if CLOUD:
            g.db = cloud.Database()
            return g.db
        g.db = sqlite3.connect(data_dir / "app.sqlite")
        g.db.row_factory = sqlite3.Row
        g.db.executescript("""
            CREATE TABLE IF NOT EXISTS accounts (
                id TEXT PRIMARY KEY, username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS threads (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
                updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS threads_owner ON threads(owner, updated);
        """)
    return g.db


@app.teardown_appcontext
def close_db(_error):
    connection = g.pop("db", None)
    if connection:
        connection.close()


def failure(message, status):
    return jsonify(error=message), status


@app.before_request
def protect():
    if not request.path.startswith("/api/"):
        return
    if request.method == "POST":
        token = session.get("csrf", "")
        if not token or not secrets.compare_digest(token, request.headers.get("X-CSRF-Token", "")):
            return failure("Recarga la página antes de continuar.", 403)
    if request.path not in {"/api/me", "/api/register", "/api/login"} and "owner" not in session:
        return failure("Inicia sesión para continuar.", 401)


@app.after_request
def private_responses(response):
    response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/me")
def me():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    return {"username": session.get("username"), "csrf": session["csrf"]}


def sign_in(owner, username):
    session.clear()
    session.update(owner=owner, username=username, csrf=secrets.token_urlsafe(24))
    return {"username": username, "csrf": session["csrf"]}


def credentials():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return "", ""
    username, password = body.get("username"), body.get("password")
    return (username.strip() if isinstance(username, str) else "", password if isinstance(password, str) else "")


@app.post("/api/register")
def register():
    username, password = credentials()
    if CLOUD:
        username = username.lower()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username) or not 12 <= len(password) <= 128:
        return failure("Usa un usuario de 3 a 32 caracteres y una contraseña de 12 a 128.", 400)
    owner = str(uuid4())
    try:
        with db() as connection:
            connection.execute("INSERT INTO accounts VALUES (?, ?, ?)", (owner, username, generate_password_hash(password)))
    except duplicate:
        return failure("Ese usuario ya está ocupado.", 409)
    return sign_in(owner, username), 201


@app.post("/api/login")
def login():
    username, password = credentials()
    if CLOUD:
        username = username.lower()
    row = db().execute("SELECT * FROM accounts WHERE username = ?", (username,)).fetchone()
    if not row or not 1 <= len(password) <= 128 or not check_password_hash(row["password_hash"], password):
        return failure("Usuario o contraseña incorrectos.", 401)
    return sign_in(row["id"], row["username"])


@app.post("/api/logout")
def logout():
    session.clear()
    return me()


@app.get("/api/threads")
def threads():
    rows = db().execute("SELECT id, title FROM threads WHERE owner = ? ORDER BY updated DESC, rowid DESC", (session["owner"],))
    return jsonify([dict(row) for row in rows])


@app.post("/api/threads")
def create_thread():
    thread_id = str(uuid4())
    with db() as connection:
        connection.execute("INSERT INTO threads(id, owner, title) VALUES (?, ?, ?)", (thread_id, session["owner"], "Nueva conversación"))
    return {"id": thread_id, "title": "Nueva conversación"}, 201


def owned_thread(thread_id):
    return db().execute("SELECT id, title FROM threads WHERE id = ? AND owner = ?", (str(thread_id), session["owner"])).fetchone()


def thread_config(thread_id):
    return {"configurable": {"thread_id": str(thread_id)}, "recursion_limit": 12}


def visible_history(messages):
    turns = []
    current = None
    for message in messages:
        if isinstance(message, HumanMessage):
            current = {"question": message.content, "sources": [], "github": False}
        elif current is not None and isinstance(message, ToolMessage):
            if message.name == "buscar_guia" and message.artifact:
                current["sources"] = message.artifact
            if message.name == "consultar_github":
                current["github"] = True
        elif current is not None and isinstance(message, AIMessage) and not message.tool_calls and message.content:
            current["answer"] = message.content
            turns.append(current)
            current = None
    return turns


@app.get("/api/threads/<uuid:thread_id>")
def open_thread(thread_id: UUID):
    row = owned_thread(thread_id)
    if not row:
        return failure("Conversación no encontrada.", 404)
    manager = cloud.PostgresSaver.from_conn_string(cloud.URL) if CLOUD else SqliteSaver.from_conn_string(str(data_dir / "checkpoints.sqlite"))
    with manager as saver:
        checkpoint = saver.get(thread_config(thread_id))
    messages = checkpoint["channel_values"].get("messages", []) if checkpoint else []
    return {**dict(row), "turns": visible_history(messages)}


@contextmanager
def agent_session():
    if CLOUD:
        with agent_lock, cloud.session_agent() as pair:
            yield pair
        return
    with agent_lock, SqliteSaver.from_conn_string(str(data_dir / "checkpoints.sqlite")) as saver:
        client = open_index()
        try:
            store = QdrantVectorStore(client, COLLECTION, embedding=embedding_model())
            yield build_agent(store, checkpointer=saver)
        finally:
            client.close()


@app.post("/api/threads/<uuid:thread_id>/messages")
def send_message(thread_id: UUID):
    row = owned_thread(thread_id)
    if not row:
        return failure("Conversación no encontrada.", 404)
    body = request.get_json(silent=True)
    value = body.get("question") if isinstance(body, dict) else None
    question = value.strip() if isinstance(value, str) else ""
    if not 1 <= len(question) <= 2000:
        return failure("Escribe una pregunta de hasta 2000 caracteres.", 400)
    try:
        with agent_session() as (agent, guide_tool):
            config = thread_config(thread_id)
            inputs = [HumanMessage(content=question)]
            # Ground Git concepts up front. The model chooses when to query a named repository.
            if re.search(r"\b(git|commits?|ramas?|fetch|pull|merge|rebase)\b", question, re.I) and not re.search(r"\w[\w.-]*/[\w.-]+", question):
                call = {"name": guide_tool.name, "args": {"pregunta": question}, "id": str(uuid4()), "type": "tool_call"}
                inputs += [AIMessage(content="", tool_calls=[call]), guide_tool.invoke(call)]
            result = agent.invoke({"messages": inputs}, config)
            turns = visible_history(result["messages"])
            if not turns or turns[-1]["question"] != question:
                raise ValueError("No se generó una respuesta completa")
    except Exception:
        app.logger.exception("Falló el tutor local")
        return failure("El tutor no pudo responder. Comprueba Ollama y el índice de la guía.", 502)
    title = question[:64] if len(turns) == 1 else row["title"]
    with db() as connection:
        connection.execute("UPDATE threads SET title = ?, updated = CURRENT_TIMESTAMP WHERE id = ?", (title, str(thread_id)))
    return {"id": str(thread_id), "title": title, "turns": turns}
