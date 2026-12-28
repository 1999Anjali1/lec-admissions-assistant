import os
import tempfile
from collections.abc import Iterator
from typing import Any

import pytest

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["LLM_API_KEY"] = ""
os.environ["EMBED_API_KEY"] = ""
os.environ["ADMIN_TOKEN"] = "test-token"
os.environ["RATE_LIMIT_PER_MINUTE"] = "1000"

from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402
from app.agent import AdmissionsAgent, AssistantTurn, ToolCall  # noqa: E402
from app.database import Base, get_engine  # noqa: E402


class FakeLLM:
    """Plays back scripted turns and records what the agent sent, so tests can check the loop."""

    def __init__(self, turns: list[AssistantTurn]) -> None:
        self.turns = list(turns)
        self.calls: list[list[dict[str, Any]]] = []

    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> AssistantTurn:
        self.calls.append([dict(m) for m in messages])
        if not self.turns:
            return AssistantTurn("(no more scripted turns)")
        return self.turns.pop(0)


def call(name: str, args: str, cid: str = "c1") -> AssistantTurn:
    return AssistantTurn(None, [ToolCall(cid, name, args)])


@pytest.fixture
def client() -> Iterator[TestClient]:
    Base.metadata.drop_all(get_engine())
    main._hits.clear()
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def use_llm(client: TestClient):  # type: ignore[no-untyped-def]
    def install(turns: list[AssistantTurn]) -> FakeLLM:
        llm = FakeLLM(turns)
        main.app.state.agent = AdmissionsAgent(llm, max_steps=6)
        return llm
    return install
