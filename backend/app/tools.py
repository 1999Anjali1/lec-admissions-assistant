"""The agent's tools. Facts come only from LEC's published information; the two booking tools
validate everything server-side, so the model cannot save a bad or unconfirmed lead."""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import Lead
from app.knowledge import load_kb
from app.retrieval import HybridRetriever

QATAR = ZoneInfo("Asia/Qatar")
SERVICES = ["1:1 Tutoring", "Special Exam Tutoring", "Entrance Preparation", "General"]
MODES = ["centre", "home", "online"]
BRANCHES = ["thumama", "bani_hajir"]
GOALS = {
    "ongoing_support": 1,
    "improve_grade": 2,
    "exam_prep": 3,
}


class ToolError(Exception):
    """Returned to the model as {"error": ...} so it can ask the user and try again."""


@dataclass
class ToolContext:
    db: Session
    retriever: HybridRetriever
    conversation_id: str
    clock: Callable[[], datetime] = lambda: datetime.now(QATAR)
    sources: dict[str, dict[str, str]] = field(default_factory=dict)
    actions: list[dict[str, Any]] = field(default_factory=list)

    def cite(self, title: str, url: str) -> None:
        self.sources.setdefault(url, {"title": title, "url": url})


# ---------- validation ----------

def normalise_phone(raw: str) -> str:
    digits = re.sub(r"[\s\-().]", "", raw or "")
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if re.fullmatch(r"[3567]\d{7}", digits):  # Qatar mobile without country code
        return "+974" + digits
    if re.fullmatch(r"\+?974[3567]\d{7}", digits):
        return "+" + digits.lstrip("+")
    if re.fullmatch(r"\+(?!974)[1-9]\d{7,14}", digits):  # other countries (LEC also serves KSA and UAE)
        return digits
    raise ToolError("That phone number doesn't look valid. Ask for a Qatar mobile (8 digits, e.g. 5512 3456) or an international number with its country code.")


def clean_name(raw: str) -> str:
    name = " ".join((raw or "").split())
    if len(name) < 2 or len(name) > 120 or not re.search(r"[^\W\d_]", name):
        raise ToolError("Ask for the full name of the parent or student.")
    return name


def clean_email(raw: str | None) -> str | None:
    if not raw:
        return None
    email = raw.strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", email):
        raise ToolError("That email address doesn't look valid. Ask again, or leave it out (it's optional).")
    return email


def pick(value: str | None, allowed: list[str], label: str, required: bool = True) -> str | None:
    if value is None or value == "":
        if required:
            raise ToolError(f"Ask for the {label}. Options: {', '.join(allowed)}.")
        return None
    for option in allowed:
        if value.strip().lower() == option.lower():
            return option
    raise ToolError(f"'{value}' is not a valid {label}. Options: {', '.join(allowed)}.")


def short(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())
    return value[:limit] or None


# ---------- tools ----------

def search_knowledge(ctx: ToolContext, query: str) -> dict[str, Any]:
    hits = ctx.retriever.search(query, k=4)
    for h in hits:
        if h.score >= 0.6 * hits[0].score:  # cite only the strong matches, not every result shown to the model
            ctx.cite(h.chunk.title, h.chunk.url)
    if not hits:
        return {"results": [], "note": "Nothing found in LEC's published information. Do not guess; offer a callback or the contact details."}
    return {"results": [{"title": h.chunk.title, "text": h.chunk.text, "source": h.chunk.url} for h in hits]}


def list_courses(ctx: ToolContext, curriculum: str | None = None) -> dict[str, Any]:
    courses = load_kb()["courses"]
    if curriculum:
        want = curriculum.strip().lower()
        courses = [c for c in courses if any(want in cur.lower() for cur in c["curricula"]) or want in c["name"].lower()]
    for c in courses:
        ctx.cite(c["name"], c["url"])
    return {
        "courses": [{"name": c["name"], "curricula": c["curricula"], "levels": c["levels"], "summary": c["summary"], "source": c["url"]} for c in courses],
        "subjects": load_kb()["subjects"],
        "note": None if courses else "No course matches that curriculum; show the full list instead.",
    }


def get_centre_info(ctx: ToolContext, topic: str | None = None) -> dict[str, Any]:
    kb = load_kb()
    contact = kb["contact"]
    t = ctx.clock()
    if t.weekday() == 4:  # Friday
        open_now, today = 14 <= t.hour < 21, contact["office_hours"]["friday"]
    else:
        open_now, today = 9 <= t.hour < 21, contact["office_hours"]["saturday_to_thursday"]
    ctx.cite("Contact details and office hours", contact["source"])
    return {
        "branches": [{k: b[k] for k in ("name", "address", "phone", "map")} for b in kb["branches"]],
        "phone": contact["phone"], "whatsapp": contact["whatsapp"], "whatsapp_link": contact["whatsapp_link"],
        "email": contact["email"], "office_hours": contact["office_hours"],
        "qatar_time_now": t.strftime("%A %H:%M"), "office_open_now": open_now, "hours_today": today,
        "response_time": contact["response_time"],
    }


def recommend_plan(ctx: ToolContext, goal: str) -> dict[str, Any]:
    goal_key = pick(goal, list(GOALS), "goal")
    assert goal_key is not None
    n = GOALS[goal_key]
    ctx.cite("How many sessions per week are recommended?", "https://lec.qa/faq")
    return {
        "sessions_per_week": f"{n}+" if goal_key == "exam_prep" else str(n),
        "basis": "LEC's published guidance: 1 a week for ongoing support, 2 to improve a grade, 3 or more for intensive exam preparation.",
        "next_step": "Book the free diagnostic assessment so LEC can match a tutor and confirm the plan.",
    }


def _save_lead(ctx: ToolContext, kind: str, confirmed: bool, **fields: Any) -> dict[str, Any]:
    if confirmed is not True:
        raise ToolError("Read the details back to the user and get a clear yes before saving. Then call again with confirmed=true.")
    existing = ctx.db.scalar(select(Lead).where(
        Lead.conversation_id == ctx.conversation_id, Lead.kind == kind, Lead.phone == fields["phone"]))
    if existing:
        return {"saved": True, "reference": f"LEC-{existing.id:05d}", "note": "Already saved earlier in this chat; not duplicated."}
    lead = Lead(kind=kind, conversation_id=ctx.conversation_id, **fields)
    ctx.db.add(lead)
    ctx.db.commit()
    ref = f"LEC-{lead.id:05d}"
    summary = {k: v for k, v in {
        "name": lead.full_name, "phone": lead.phone, "service": lead.service, "grade": lead.grade,
        "subjects": lead.subjects, "mode": lead.mode, "branch": lead.branch, "preferred_time": lead.preferred_time,
    }.items() if v}
    ctx.actions.append({"type": kind, "reference": ref, "name": lead.full_name, "summary": summary})
    return {"saved": True, "reference": ref, "follow_up": load_kb()["contact"]["response_time"]}


def book_free_assessment(
    ctx: ToolContext, full_name: str, phone: str, service: str, grade: str, subjects: str, mode: str,
    confirmed: bool, branch: str | None = None, preferred_time: str | None = None,
    email: str | None = None, notes: str | None = None,
) -> dict[str, Any]:
    chosen_mode = pick(mode, MODES, "learning mode")
    chosen_branch = pick(branch, BRANCHES, "branch", required=False)
    if chosen_mode != "centre":
        chosen_branch = None
    if not (grade or "").strip():
        raise ToolError("Ask which grade or school year the student is in.")
    if not (subjects or "").strip():
        raise ToolError("Ask which subjects or exams the student needs help with.")
    return _save_lead(
        ctx, "assessment", confirmed,
        full_name=clean_name(full_name), phone=normalise_phone(phone), email=clean_email(email),
        service=pick(service, SERVICES, "service"), grade=short(grade, 60), subjects=short(subjects, 200),
        mode=chosen_mode, branch=chosen_branch, preferred_time=short(preferred_time, 120), notes=short(notes, 1000),
    )


def request_callback(
    ctx: ToolContext, full_name: str, phone: str, confirmed: bool,
    preferred_time: str | None = None, notes: str | None = None,
) -> dict[str, Any]:
    return _save_lead(
        ctx, "callback", confirmed,
        full_name=clean_name(full_name), phone=normalise_phone(phone),
        preferred_time=short(preferred_time, 120), notes=short(notes, 1000),
    )


TOOLS: dict[str, Callable[..., dict[str, Any]]] = {
    "search_knowledge": search_knowledge,
    "list_courses": list_courses,
    "get_centre_info": get_centre_info,
    "recommend_plan": recommend_plan,
    "book_free_assessment": book_free_assessment,
    "request_callback": request_callback,
}


def _fn(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": properties, "required": required}}}


TOOL_SCHEMAS = [
    _fn("search_knowledge", "Search LEC's published information (courses, curricula, subjects, tutors, online and home tuition, fees policy, enrolment, results). Use for any factual question.",
        {"query": {"type": "string", "description": "The question, in English."}}, ["query"]),
    _fn("list_courses", "List LEC's courses and subjects, optionally filtered by curriculum (e.g. IB, Cambridge, Edexcel, British, SAT).",
        {"curriculum": {"type": "string"}}, []),
    _fn("get_centre_info", "Branch addresses, phone, WhatsApp, email, office hours, and whether the office is open right now (Qatar time).",
        {"topic": {"type": "string", "enum": ["branches", "hours", "contact", "all"], "description": "What the user asked about"}}, []),
    _fn("recommend_plan", "Recommend how many sessions a week, based on LEC's published guidance.",
        {"goal": {"type": "string", "enum": list(GOALS)}}, ["goal"]),
    _fn("book_free_assessment", "Book LEC's free diagnostic assessment. Collect the details first, read them back, and only call with confirmed=true after the user clearly agrees.", {
        "full_name": {"type": "string"}, "phone": {"type": "string"},
        "service": {"type": "string", "enum": SERVICES}, "grade": {"type": "string", "description": "Current grade or school year"},
        "subjects": {"type": "string"}, "mode": {"type": "string", "enum": MODES},
        "branch": {"type": "string", "enum": BRANCHES, "description": "Only for centre classes"},
        "preferred_time": {"type": "string"}, "email": {"type": "string"}, "notes": {"type": "string"},
        "confirmed": {"type": "boolean", "description": "True only after the user confirmed the details"},
    }, ["full_name", "phone", "service", "grade", "subjects", "mode", "confirmed"]),
    _fn("request_callback", "Ask an LEC consultant to call the user back. Read the details back first and only call with confirmed=true after the user agrees.", {
        "full_name": {"type": "string"}, "phone": {"type": "string"}, "preferred_time": {"type": "string"},
        "notes": {"type": "string"}, "confirmed": {"type": "boolean"},
    }, ["full_name", "phone", "confirmed"]),
]
