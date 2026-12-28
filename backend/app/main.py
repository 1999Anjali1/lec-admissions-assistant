"""HTTP API and static pages."""
from __future__ import annotations

import logging
import secrets
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import AdmissionsAgent, AgentResult, OfflineResponder, OpenAICompatibleLLM
from app.config import Settings, get_settings
from app.database import Conversation, Lead, Message, get_db, get_engine, init_db
from app.retrieval import HybridRetriever, OpenAICompatibleEmbedder, VectorIndex
from app.tools import ToolContext

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("assistant")
FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


def build_retriever(settings: Settings) -> HybridRetriever:
    if not settings.embeddings_enabled:
        return HybridRetriever()
    try:
        embedder = OpenAICompatibleEmbedder(settings.embed_base_url or settings.llm_base_url,
                                            settings.embed_api_key or settings.llm_api_key, settings.embed_model)
        index = VectorIndex(get_engine(), embedder, settings.embed_model)
        index.build(HybridRetriever().chunks)
        return HybridRetriever(index)
    except Exception:
        log.exception("could not build the semantic index; using keyword search only")
        return HybridRetriever()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    init_db()
    app.state.retriever = build_retriever(settings)
    app.state.offline = OfflineResponder()
    app.state.agent = (AdmissionsAgent(OpenAICompatibleLLM(settings.llm_base_url, settings.llm_api_key,
                                                            settings.llm_models, settings.llm_timeout_seconds),
                                       settings.max_agent_steps)
                       if settings.llm_enabled else None)
    log.info("ready: llm=%s semantic_search=%s", settings.llm_enabled, app.state.retriever.vectors is not None)
    yield


app = FastAPI(title="LEC Admissions Assistant (unofficial demo)", lifespan=lifespan)
DB = Annotated[Session, Depends(get_db)]

_hits: dict[str, deque[float]] = defaultdict(deque)


def rate_limit(request: Request) -> None:
    limit = get_settings().rate_limit_per_minute
    key = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
    now, q = time.monotonic(), _hits[key]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "Too many messages. Please wait a minute.")
    q.append(now)


class ChatIn(BaseModel):
    message: str = Field(min_length=1)
    conversation_id: str | None = Field(default=None, max_length=32)


class ChatOut(BaseModel):
    conversation_id: str
    reply: str
    sources: list[dict[str, str]]
    actions: list[dict[str, Any]]
    steps: list[dict[str, Any]]  # the tools the agent used, shown as "How I answered"
    elapsed_ms: int
    mode: Literal["ai", "offline"]


@app.get("/api/health")
def health(request: Request) -> dict[str, Any]:
    return {"status": "ok", "llm": request.app.state.agent is not None,
            "semantic_search": request.app.state.retriever.vectors is not None}


@app.post("/api/chat", response_model=ChatOut, dependencies=[Depends(rate_limit)])
def chat(body: ChatIn, request: Request, db: DB) -> ChatOut:
    settings = get_settings()
    text = body.message.strip()
    if not text:
        raise HTTPException(422, "Message is empty.")
    if len(text) > settings.max_message_chars:
        raise HTTPException(422, f"Please keep messages under {settings.max_message_chars} characters.")

    convo = db.get(Conversation, body.conversation_id) if body.conversation_id else None
    if convo is None:  # never trust an unknown id from the browser: start a fresh conversation
        convo = Conversation()
        db.add(convo)
        db.commit()
    rows = db.scalars(select(Message).where(Message.conversation_id == convo.id)
                      .order_by(Message.id.desc()).limit(settings.max_history_messages)).all()
    history = [{"role": m.role, "content": m.content} for m in reversed(rows)]

    started = time.perf_counter()
    ctx = ToolContext(db=db, retriever=request.app.state.retriever, conversation_id=convo.id)
    mode: Literal["ai", "offline"] = "ai"
    result: AgentResult
    if request.app.state.agent is None:
        result, mode = request.app.state.offline.run(ctx, history, text), "offline"
    else:
        try:
            result = request.app.state.agent.run(ctx, history, text)
        except Exception:  # the model provider is down or over quota: still answer from the facts
            log.exception("LLM call failed; answering in basic mode. Run `python -m app.check_llm` to see why.")
            ctx = ToolContext(db=db, retriever=request.app.state.retriever, conversation_id=convo.id)
            result, mode = OfflineResponder("llm_error").run(ctx, history, text), "offline"

    db.add_all([Message(conversation_id=convo.id, role="user", content=text),
                Message(conversation_id=convo.id, role="assistant", content=result.reply, sources=result.sources)])
    db.commit()
    log.info("chat %s tools=%s actions=%d", convo.id[:8], result.tool_trace, len(result.actions))
    steps = [{"tool": s.split(":")[0], "ok": s.endswith(": ok")} for s in result.tool_trace]
    return ChatOut(conversation_id=convo.id, reply=result.reply, sources=result.sources, actions=result.actions,
                   steps=steps, elapsed_ms=int((time.perf_counter() - started) * 1000), mode=mode)


# ---------- staff ----------

def require_staff(authorization: Annotated[str | None, Header()] = None) -> None:
    settings = get_settings()
    if settings.admin_token == "change-me" and not settings.database_url.startswith("sqlite"):
        raise HTTPException(503, "Set ADMIN_TOKEN to enable the staff dashboard.")
    token = (authorization or "").removeprefix("Bearer ").strip()
    if not token or not secrets.compare_digest(token, settings.admin_token):
        raise HTTPException(401, "Wrong staff token.")


Staff = Depends(require_staff)


class LeadOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    kind: str
    full_name: str
    phone: str
    email: str | None
    service: str | None
    grade: str | None
    subjects: str | None
    mode: str | None
    branch: str | None
    preferred_time: str | None
    notes: str | None
    status: str
    conversation_id: str | None
    created_at: Any


class LeadUpdate(BaseModel):
    status: Literal["new", "contacted", "closed"]


@app.get("/api/staff/leads", response_model=list[LeadOut], dependencies=[Staff])
def list_leads(db: DB, status: str | None = None) -> list[Lead]:
    q = select(Lead).order_by(Lead.id.desc()).limit(500)
    if status:
        q = q.where(Lead.status == status)
    return list(db.scalars(q))


@app.patch("/api/staff/leads/{lead_id}", response_model=LeadOut, dependencies=[Staff])
def update_lead(lead_id: int, body: LeadUpdate, db: DB) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(404, "Lead not found.")
    lead.status = body.status
    db.commit()
    return lead


@app.get("/api/staff/conversations/{conversation_id}", dependencies=[Staff])
def get_conversation(conversation_id: str, db: DB) -> list[dict[str, Any]]:
    if db.get(Conversation, conversation_id) is None:
        raise HTTPException(404, "Conversation not found.")
    msgs = db.scalars(select(Message).where(Message.conversation_id == conversation_id).order_by(Message.id))
    return [{"role": m.role, "content": m.content, "at": m.created_at} for m in msgs]


if FRONTEND.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
