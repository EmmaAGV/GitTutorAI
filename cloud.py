"""Adaptador para PostgreSQL, pgvector, Groq y LangGraph."""
import os
import re
import json
import hashlib
import unicodedata
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from langgraph.checkpoint.postgres import PostgresSaver
from langchain_core.tools import tool
from langchain.agents import create_agent
from langchain_groq import ChatGroq
from langchain_text_splitters import RecursiveCharacterTextSplitter

URL = os.environ["DATABASE_URL"]


def embed(text):
    """Vector léxico de palabras y trigramas. Hash estable entre procesos."""
    clean = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    words = re.findall(r"[a-z0-9]+", clean)
    aliases = {"ramas":"rama", "branch":"rama", "commits":"commit", "enmendar":"amend",
               "modificar":"corregir", "cambiar":"corregir", "subir":"push", "descargar":"fetch"}
    v = [0] * 1024
    for w in words:
        if len(w)<3 or w in "git como para por con una del que los las antes desde esta sin hay puedo mas usa".split():
            continue
        w = aliases.get(w,w)
        for term,weight in [(w,4)] + [("#"+w[i:i+3],1) for i in range(len(w)-2)]:
            ix = int.from_bytes(hashlib.blake2s(term.encode(),digest_size=2).digest(),"big") % len(v)
            v[ix] += weight
    if not any(v):
        v[0] = 1
    return json.dumps(v)


def setup():
    from tutor import GUIDE, CHUNK_SIZE, OVERLAP
    with PostgresSaver.from_conn_string(URL) as saver:
        saver.setup()
    with psycopg.connect(URL) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute("CREATE TABLE IF NOT EXISTS accounts(id text PRIMARY KEY,username text UNIQUE NOT NULL,password_hash text NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS threads(id text PRIMARY KEY,owner text REFERENCES accounts(id),title text NOT NULL,updated timestamptz DEFAULT now(),rowid bigserial)")
        conn.execute("CREATE TABLE IF NOT EXISTS guide(section text,body text,embedding vector(1024))")
        conn.execute("LOCK TABLE guide IN EXCLUSIVE MODE")
        conn.execute("DELETE FROM guide")
        splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE,chunk_overlap=OVERLAP)
        for part in re.split(r"(?m)^## ",GUIDE.read_text(encoding="utf8"))[1:]:
            title,_,body = part.partition("\n")
            for chunk in splitter.split_text(body.strip()):
                conn.execute("INSERT INTO guide VALUES (%s,%s,%s::vector)",(title,chunk,embed((title+" ")*3+chunk)))


class Database:
    def __init__(self):
        self.conn = psycopg.connect(URL,autocommit=True,row_factory=dict_row)

    def execute(self,sql,args=()):
        return self.conn.execute(sql.replace("?","%s"),args)

    def __enter__(self):
        return self

    def __exit__(self,*args):
        pass

    def close(self):
        self.conn.close()


@tool(response_format="content_and_artifact")
def buscar_guia(pregunta: str):
    """Busca en la guía del curso pasajes de Git con su fuente."""
    with psycopg.connect(URL) as conn:
        rows = conn.execute("SELECT section,body FROM guide ORDER BY embedding <=> %s::vector LIMIT 3",(embed(pregunta),)).fetchall()
    passages = [dict(referencia=i,archivo="knowledge/guia_git.md",seccion=t,pasaje=b)
                for i,(t,b) in enumerate(rows,1)]
    return json.dumps(passages,ensure_ascii=False),passages


@contextmanager
def session_agent():
    from tutor import SYSTEM_PROMPT, consultar_github
    with PostgresSaver.from_conn_string(URL) as saver:
        model = ChatGroq(model=os.getenv("GROQ_MODEL","openai/gpt-oss-20b"),temperature=0,
                         max_tokens=1400,timeout=35,max_retries=1)
        yield create_agent(model,tools=[buscar_guia,consultar_github],system_prompt=SYSTEM_PROMPT,
                           checkpointer=saver),buscar_guia


if __name__ == "__main__":
    from waitress import serve
    from web_app import app
    if not os.getenv("GROQ_API_KEY") or not os.getenv("GITTUTOR_SECRET_KEY"):
        raise RuntimeError("Falta configurar Groq o la clave de sesión")
    setup()
    serve(app,host="0.0.0.0",port=int(os.getenv("PORT","8080")))
