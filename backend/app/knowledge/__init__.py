"""Loads LEC's public information and turns it into searchable chunks."""
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

KB_PATH = Path(__file__).parent / "lec_knowledge.json"


@dataclass(frozen=True)
class Chunk:
    id: str
    title: str
    text: str
    url: str


@lru_cache
def load_kb() -> dict[str, Any]:
    with KB_PATH.open(encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)
    return data


@lru_cache
def build_chunks() -> tuple[Chunk, ...]:
    """One chunk per fact group, so search results point at a clear source."""
    kb = load_kb()
    chunks: list[Chunk] = []
    c = kb["centre"]
    chunks.append(Chunk(
        "centre", "About LEC",
        f"{c['summary']} Founded in {c['founded']}. Memberships: {'; '.join(c['memberships'])}.",
        c["source"],
    ))
    ct = kb["contact"]
    hours = ct["office_hours"]
    chunks.append(Chunk(
        "contact", "Contact details and office hours",
        f"Phone {ct['phone']}. WhatsApp {ct['whatsapp']}. Email {ct['email']}. "
        f"Office hours: Saturday to Thursday {hours['saturday_to_thursday']}; Friday {hours['friday']}. "
        f"{ct['response_time']}",
        ct["source"],
    ))
    for b in kb["branches"]:
        chunks.append(Chunk(
            f"branch-{b['id']}", b["name"],
            f"{b['name']}: {b['address']}. Phone {b['phone']}. Map: {b['map']}.",
            b["source"],
        ))
    modes = " ".join(f"{m['name']}: {m['details']}" for m in kb["delivery_modes"])
    chunks.append(Chunk("delivery-modes", "Ways to learn: home, centre or online", modes, "https://lec.qa/courses"))
    subjects = " ".join(f"{area}: {', '.join(items)}." for area, items in kb["subjects"].items())
    chunks.append(Chunk("subjects", "Subjects taught", subjects, "https://lec.qa/courses"))
    for course in kb["courses"]:
        chunks.append(Chunk(
            f"course-{course['id']}", course["name"],
            f"{course['name']}. Curricula: {', '.join(course['curricula'])}. Levels: {course['levels']}. "
            f"{course['summary']}",
            course["url"],
        ))
    for i, faq in enumerate(kb["faqs"]):
        chunks.append(Chunk(f"faq-{i}", faq["q"], f"{faq['q']} {faq['a']}", faq["source"]))
    return tuple(chunks)
