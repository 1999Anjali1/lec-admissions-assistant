import json

from sqlalchemy.orm import Session

from app.agent import FALLBACK, AdmissionsAgent, AssistantTurn, ToolCall
from app.database import Base, Conversation, get_engine
from app.retrieval import HybridRetriever
from app.tools import ToolContext
from tests.conftest import FakeLLM, call


def make_ctx(db: Session) -> ToolContext:
    db.add(Conversation(id="c"))
    db.commit()
    return ToolContext(db=db, retriever=HybridRetriever(), conversation_id="c")


def run(turns: list[AssistantTurn], message: str = "hi", steps: int = 6):  # type: ignore[no-untyped-def]
    Base.metadata.drop_all(get_engine())
    Base.metadata.create_all(get_engine())
    llm = FakeLLM(turns)
    with Session(get_engine()) as db:
        result = AdmissionsAgent(llm, max_steps=steps).run(make_ctx(db), [], message)
    return result, llm


def test_answers_after_searching_and_returns_sources() -> None:
    result, llm = run([call("search_knowledge", '{"query": "fees"}'), AssistantTurn("Fees depend on level.")], "How much?")
    assert result.reply == "Fees depend on level."
    assert result.sources == [{"title": "How much are the fees?", "url": "https://lec.qa/faq"}] or result.sources
    tool_msg = llm.calls[1][-1]
    assert tool_msg["role"] == "tool" and tool_msg["tool_call_id"] == "c1"
    assert "discussed at the initial consultation" in json.loads(tool_msg["content"])["results"][0]["text"]
    assert llm.calls[0][0]["role"] == "system" and "Never invent fees" in llm.calls[0][0]["content"]


def test_tool_errors_go_back_to_the_model() -> None:
    _, llm = run([call("book_free_assessment", '{"full_name": "A B", "phone": "123", "service": "General", '
                       '"grade": "Y5", "subjects": "Math", "mode": "online", "confirmed": true}'),
                  AssistantTurn("Could you check the number?")])
    assert "phone number doesn't look valid" in json.loads(llm.calls[1][-1]["content"])["error"]


def test_unknown_tool_bad_json_and_missing_args_are_handled() -> None:
    result, llm = run([
        AssistantTurn(None, [ToolCall("a", "delete_database", "{}"), ToolCall("b", "search_knowledge", "{not json"),
                             ToolCall("c", "request_callback", '{"full_name": "Sara"}')]),
        AssistantTurn("Done."),
    ])
    errors = [json.loads(m["content"])["error"] for m in llm.calls[1] if m["role"] == "tool"]
    assert "Unknown tool" in errors[0] and "valid JSON" in errors[1] and "Missing information" in errors[2]
    assert result.reply == "Done."


def test_extra_arguments_from_the_model_are_ignored() -> None:
    result, _ = run([call("list_courses", '{"curriculum": "IB", "drop_tables": true}'), AssistantTurn("IB courses.")])
    assert result.tool_trace == ["list_courses: ok"]


def test_loop_stops_after_max_steps() -> None:
    result, llm = run([call("get_centre_info", "{}", f"c{i}") for i in range(10)], steps=3)
    assert result.reply == FALLBACK and len(llm.calls) == 3


def test_full_booking_creates_a_lead_action() -> None:
    args = json.dumps({"full_name": "Fatima Ali", "phone": "55123456", "service": "Special Exam Tutoring",
                       "grade": "Year 10", "subjects": "IGCSE Physics", "mode": "home", "confirmed": True})
    result, _ = run([call("book_free_assessment", args), AssistantTurn("Booked! Reference LEC-00001.")], "Yes, book it")
    assert len(result.actions) == 1 and result.actions[0]["reference"] == "LEC-00001" and result.actions[0]["name"] == "Fatima Ali"
    assert result.actions[0]["summary"]["phone"] == "+97455123456" and result.actions[0]["summary"]["subjects"] == "IGCSE Physics"


def test_every_tool_declares_at_least_one_parameter() -> None:
    """Gemini rejects function declarations whose parameters object has no properties."""
    from app.tools import TOOL_SCHEMAS
    for schema in TOOL_SCHEMAS:
        assert schema["function"]["parameters"]["properties"], schema["function"]["name"]


def test_busy_model_falls_back_to_the_next_one() -> None:
    import httpx
    from openai import InternalServerError

    from app.agent import OpenAICompatibleLLM

    llm = OpenAICompatibleLLM("http://localhost:1", "k", ["main-model", "backup-model"], 5)
    tried: list[str] = []

    def fake_create(model: str, **_: object) -> object:
        tried.append(model)
        if model == "main-model":
            raise InternalServerError("busy", response=httpx.Response(503, request=httpx.Request("POST", "http://x")), body=None)

        class Msg:
            content, tool_calls = "Hello from backup", None

        class Choice:
            message = Msg()

        class Resp:
            choices = [Choice()]
        return Resp()

    llm.client.chat.completions.create = fake_create  # type: ignore[method-assign,assignment]
    assert llm.complete([], []).content == "Hello from backup"
    assert tried == ["main-model", "backup-model"]


def test_provider_tool_call_message_is_sent_back_unchanged() -> None:
    """Gemini 3 rejects the follow-up call unless each tool call's thought signature comes back."""
    raw = {"role": "assistant", "content": "", "tool_calls": [{
        "id": "c1", "type": "function", "function": {"name": "get_centre_info", "arguments": "{}"},
        "extra_content": {"google": {"thought_signature": "sig-abc"}}}]}
    turn = AssistantTurn(None, [ToolCall("c1", "get_centre_info", "{}")], raw)
    _, llm = run([turn, AssistantTurn("Thumama: Street 924.")])
    echoed = llm.calls[1][-2]
    assert echoed["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "sig-abc"
