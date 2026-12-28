from datetime import datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import Base, Lead, get_engine
from app.retrieval import HybridRetriever
from app.tools import (
    QATAR,
    ToolContext,
    ToolError,
    book_free_assessment,
    get_centre_info,
    list_courses,
    normalise_phone,
    recommend_plan,
    request_callback,
    search_knowledge,
)


@pytest.fixture
def ctx():  # type: ignore[no-untyped-def]
    Base.metadata.drop_all(get_engine())
    Base.metadata.create_all(get_engine())
    with Session(get_engine()) as db:
        from app.database import Conversation
        db.add(Conversation(id="conv1"))
        db.commit()
        yield ToolContext(db=db, retriever=HybridRetriever(), conversation_id="conv1")


def lead_count(ctx: ToolContext) -> int:
    return ctx.db.scalar(select(func.count()).select_from(Lead)) or 0


BOOKING = dict(full_name="Fatima Ali", phone="5512 3456", service="Special Exam Tutoring",
               grade="Year 10", subjects="IGCSE Physics", mode="centre", branch="thumama")


@pytest.mark.parametrize("raw,expected", [
    ("55123456", "+97455123456"), ("5512 3456", "+97455123456"), ("+974 3312-3456", "+97433123456"),
    ("00974 66123456", "+97466123456"), ("974 77123456", "+97477123456"), ("+966 50 123 4567", "+966501234567"),
])
def test_phone_numbers_are_normalised(raw: str, expected: str) -> None:
    assert normalise_phone(raw) == expected


@pytest.mark.parametrize("raw", ["1234", "44123456", "+974 4412 3456", "hello", ""])
def test_bad_phone_numbers_are_rejected(raw: str) -> None:
    with pytest.raises(ToolError):
        normalise_phone(raw)


def test_booking_needs_confirmation(ctx: ToolContext) -> None:
    with pytest.raises(ToolError, match="confirmed"):
        book_free_assessment(ctx, confirmed=False, **BOOKING)
    assert lead_count(ctx) == 0


def test_confirmed_booking_is_saved_once(ctx: ToolContext) -> None:
    first = book_free_assessment(ctx, confirmed=True, **BOOKING)
    assert first["reference"] == "LEC-00001"
    again = book_free_assessment(ctx, confirmed=True, **BOOKING)
    assert again["reference"] == "LEC-00001" and "not duplicated" in again["note"]
    assert lead_count(ctx) == 1
    lead = ctx.db.scalar(select(Lead))
    assert lead is not None and lead.phone == "+97455123456" and lead.branch == "thumama"
    assert len(ctx.actions) == 1 and ctx.actions[0]["reference"] == "LEC-00001" and ctx.actions[0]["name"] == "Fatima Ali"
    assert ctx.actions[0]["summary"]["phone"] == "+97455123456" and ctx.actions[0]["summary"]["subjects"] == "IGCSE Physics"


def test_branch_is_dropped_for_online_lessons(ctx: ToolContext) -> None:
    book_free_assessment(ctx, confirmed=True, **{**BOOKING, "mode": "Online"})
    lead = ctx.db.scalar(select(Lead))
    assert lead is not None and lead.mode == "online" and lead.branch is None


@pytest.mark.parametrize("field,value,message", [
    ("service", "Swimming", "valid service"), ("mode", "", "learning mode"), ("grade", " ", "grade"),
    ("full_name", "1", "full name"), ("branch", "Lusail", "valid branch"),
])
def test_booking_validation(ctx: ToolContext, field: str, value: str, message: str) -> None:
    with pytest.raises(ToolError, match=message):
        book_free_assessment(ctx, confirmed=True, **{**BOOKING, field: value})
    assert lead_count(ctx) == 0


def test_callback(ctx: ToolContext) -> None:
    out = request_callback(ctx, full_name="Omar", phone="66112233", preferred_time="after 5pm", confirmed=True)
    assert out["saved"] and lead_count(ctx) == 1


def test_search_cites_sources(ctx: ToolContext) -> None:
    out = search_knowledge(ctx, "fees")
    assert out["results"][0]["source"] == "https://lec.qa/faq"
    assert "https://lec.qa/faq" in ctx.sources


def test_search_with_no_match_tells_the_model_not_to_guess(ctx: ToolContext) -> None:
    assert "Do not guess" in search_knowledge(ctx, "capital of France")["note"]


def test_list_courses_filters_by_curriculum(ctx: ToolContext) -> None:
    names = [c["name"] for c in list_courses(ctx, "edexcel")["courses"]]
    assert set(names) == {"IGCSE Tuition", "AS & A Level", "Edexcel International"}
    assert len(list_courses(ctx)["courses"]) == 9


@pytest.mark.parametrize("when,open_now", [
    (datetime(2026, 12, 25, 10, 0, tzinfo=QATAR), False),   # Friday morning
    (datetime(2026, 12, 25, 15, 0, tzinfo=QATAR), True),    # Friday afternoon
    (datetime(2026, 12, 26, 9, 30, tzinfo=QATAR), True),    # Saturday
    (datetime(2026, 12, 26, 21, 5, tzinfo=QATAR), False),   # Saturday night
])
def test_office_open_now(ctx: ToolContext, when: datetime, open_now: bool) -> None:
    ctx.clock = lambda: when
    assert get_centre_info(ctx)["office_open_now"] is open_now


def test_recommend_plan_follows_published_guidance(ctx: ToolContext) -> None:
    assert recommend_plan(ctx, "improve_grade")["sessions_per_week"] == "2"
    assert recommend_plan(ctx, "exam_prep")["sessions_per_week"] == "3+"
    with pytest.raises(ToolError):
        recommend_plan(ctx, "daily")
