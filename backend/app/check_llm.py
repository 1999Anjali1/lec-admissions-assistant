"""Check the AI connection: python -m app.check_llm

Sends one small chat request with the real tools, and one embedding request, and prints
exactly what worked or the provider's error message."""
import sys

from app.config import get_settings


def main() -> int:
    s = get_settings()
    key = s.llm_api_key
    print(f"Provider URL : {s.llm_base_url}")
    print(f"Chat models  : {', '.join(s.llm_models)} (main first, then backups)")
    print(f"API key      : {'missing' if not key else key[:6] + '…' + key[-4:]}")
    if not key:
        print("\nNo LLM_API_KEY found. Put it in backend/.env and run this from the backend folder.")
        return 1

    from datetime import datetime

    from openai import OpenAI
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.agent import AdmissionsAgent, OpenAICompatibleLLM
    from app.database import Base, Conversation
    from app.retrieval import HybridRetriever
    from app.tools import QATAR, ToolContext

    ok = False
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    print()
    for model in s.llm_models:
        llm = OpenAICompatibleLLM(s.llm_base_url, key, [model], 30)
        try:
            with Session(engine) as db:
                db.add(Conversation(id=model[:32]))
                db.commit()
                ctx = ToolContext(db=db, retriever=HybridRetriever(), conversation_id=model[:32],
                                  clock=lambda: datetime.now(QATAR))
                result = AdmissionsAgent(llm, max_steps=4).run(ctx, [], "Where is the Thumama centre?")
            used = ", ".join(result.tool_trace) or "no tools"
            good = bool(result.tool_trace) and "924" in result.reply
            print(f"Chat {model:<24}: {'OK' if good else 'CHECK'} (tools: {used})")
            print(f"   reply: {result.reply[:140]!r}")
            ok = ok or good
        except Exception as e:
            print(f"Chat {model:<24}: FAILED  {type(e).__name__}: {str(e)[:300]}")

    e_client = OpenAI(base_url=s.embed_base_url or s.llm_base_url, api_key=s.embed_api_key or key, timeout=30)
    try:
        v = e_client.embeddings.create(model=s.embed_model, input=["IGCSE physics tuition"]).data[0].embedding
        print(f"Embeddings   : OK ({len(v)} dimensions, model {s.embed_model})")
    except Exception as e:
        print(f"Embeddings   : FAILED (search still works with keywords)\n{type(e).__name__}: {e}")

    print("\nAt least one chat model works: restart the app." if ok
          else "\nNo chat model worked. 503 = busy, try again in a few minutes. 404 = wrong model name.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
