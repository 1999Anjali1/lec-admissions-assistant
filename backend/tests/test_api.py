import json

from fastapi.testclient import TestClient

from app import main
from app.agent import AssistantTurn
from app.config import get_settings
from tests.conftest import call

AUTH = {"Authorization": "Bearer test-token"}


def test_health_reports_offline_mode(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok", "llm": False, "semantic_search": False}


def test_offline_chat_answers_from_facts_and_keeps_the_conversation(client: TestClient) -> None:
    r = client.post("/api/chat", json={"message": "Do you have female home tutors?"}).json()
    assert r["mode"] == "offline" and "Female tutors are available" in r["reply"]
    assert any(s["url"] == "https://lec.qa/faq" for s in r["sources"])
    r2 = client.post("/api/chat", json={"message": "and online?", "conversation_id": r["conversation_id"]}).json()
    assert r2["conversation_id"] == r["conversation_id"]


def test_unknown_conversation_id_starts_a_new_one(client: TestClient) -> None:
    r = client.post("/api/chat", json={"message": "hello", "conversation_id": "made-up"}).json()
    assert r["conversation_id"] != "made-up"


def test_message_limits(client: TestClient) -> None:
    assert client.post("/api/chat", json={"message": "   "}).status_code == 422
    assert client.post("/api/chat", json={"message": "x" * 1001}).status_code == 422


def test_rate_limit(client: TestClient) -> None:
    settings = get_settings()
    old, settings.rate_limit_per_minute = settings.rate_limit_per_minute, 2
    try:
        codes = [client.post("/api/chat", json={"message": "fees"}).status_code for _ in range(3)]
    finally:
        settings.rate_limit_per_minute = old
    assert codes == [200, 200, 429]


def test_ai_booking_flow_reaches_the_staff_dashboard(client: TestClient, use_llm) -> None:  # type: ignore[no-untyped-def]
    args = json.dumps({"full_name": "Fatima Ali", "phone": "5512 3456", "service": "Special Exam Tutoring",
                       "grade": "Year 10", "subjects": "IGCSE Physics", "mode": "centre", "branch": "bani_hajir",
                       "preferred_time": "Sunday after 4pm", "confirmed": True})
    llm = use_llm([call("book_free_assessment", args), AssistantTurn("Booked. Your reference is LEC-00001.")])
    r = client.post("/api/chat", json={"message": "Yes, please book it"}).json()
    assert r["mode"] == "ai" and r["actions"][0]["reference"] == "LEC-00001"
    assert r["steps"] == [{"tool": "book_free_assessment", "ok": True}] and r["elapsed_ms"] >= 0
    assert r["actions"][0]["summary"]["branch"] == "bani_hajir"

    assert client.get("/api/staff/leads").status_code == 401
    assert client.get("/api/staff/leads", headers={"Authorization": "Bearer wrong"}).status_code == 401
    leads = client.get("/api/staff/leads", headers=AUTH).json()
    assert leads[0]["phone"] == "+97455123456" and leads[0]["branch"] == "bani_hajir"

    assert client.patch(f"/api/staff/leads/{leads[0]['id']}", json={"status": "contacted"}, headers=AUTH).json()["status"] == "contacted"
    assert client.patch(f"/api/staff/leads/{leads[0]['id']}", json={"status": "deleted"}, headers=AUTH).status_code == 422
    chat_log = client.get(f"/api/staff/conversations/{r['conversation_id']}", headers=AUTH).json()
    assert [m["role"] for m in chat_log] == ["user", "assistant"]

    # the second message carries the first exchange as history
    use_llm([AssistantTurn("Anything else?")])
    client.post("/api/chat", json={"message": "thanks", "conversation_id": r["conversation_id"]})
    sent = main.app.state.agent.llm.calls[0]
    assert [m["role"] for m in sent] == ["system", "user", "assistant", "user"]
    assert llm.calls  # first fake was used


def test_llm_outage_falls_back_to_offline_answers(client: TestClient, use_llm) -> None:  # type: ignore[no-untyped-def]
    class Broken:
        def complete(self, *a, **k):  # type: ignore[no-untyped-def]
            raise RuntimeError("quota exceeded")

    use_llm([])
    main.app.state.agent.llm = Broken()
    r = client.post("/api/chat", json={"message": "Where is the Thumama centre?"}).json()
    assert r["mode"] == "offline" and "Street 924" in r["reply"]


def test_chat_page_is_served(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200 and "Unofficial portfolio demo" in page.text
    assert client.get("/staff.html").status_code == 200
