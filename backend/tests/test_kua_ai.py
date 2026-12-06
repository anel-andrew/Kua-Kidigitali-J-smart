"""KUA AI acceptance & security tests:
- Platform guide & free/paid course discovery (public metadata only; drafts hidden)
- Learner progress tracking, locks, assessments, grades, and payments (no Option.correct leak)
- PDF resource text extraction & indexing (`pypdf`)
- Ungraded conversational study-practice quizzes (never mutates official assessments/grades)
- Multi-turn conversation persistence & strict cross-user 404 isolation
- OpenRouter chat/tool-calling & embeddings HTTP adapter verification
"""

from __future__ import annotations

import io
import json
from collections.abc import Sequence
from typing import Any

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import Settings
from app.integrations.ai.providers import (
    AIUnavailableError,
    ChatTurn,
    OpenRouterChat,
    OpenRouterEmbeddings,
    Passage,
    ToolExecutor,
    TutorAnswer,
    get_chat_provider,
    get_embedding_provider,
)
from tests.conftest import Person
from tests.test_ai_analytics_slice import FakeEmbeddings, ask, course_with_texts, reindex
from tests.test_assessment_slice import add_assessment, enroll, mcq
from tests.test_course_slice import API, add_unit, create_course, ok, upload


def make_text_pdf_bytes(text: str) -> bytes:
    """Create a valid minimal single-page PDF containing readable ASCII text for pypdf."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET\n".encode("latin-1")
    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets: list[int] = [0]

    def add_obj(body: bytes) -> None:
        offsets.append(buf.tell())
        idx = len(offsets) - 1
        buf.write(f"{idx} 0 obj\n".encode("ascii"))
        buf.write(body)
        buf.write(b"\nendobj\n")

    add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
    add_obj(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    add_obj(
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
    )
    add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    add_obj(f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"endstream")
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return buf.getvalue()


class FakeKuaAgent:
    """Deterministic tool-calling test agent simulating OpenRouter / Claude KUA AI."""

    def __init__(self) -> None:
        self.tool_outputs: list[tuple[str, dict[str, Any]]] = []
        self.histories: list[list[ChatTurn]] = []
        self.passages_seen: list[list[Passage]] = []

    async def answer(self, *, question: str, passages: Sequence[Passage]) -> TutorAnswer:
        return await self.respond(question=question, passages=passages)

    async def respond(
        self,
        *,
        question: str,
        passages: Sequence[Passage] = (),
        history: Sequence[ChatTurn] = (),
        tools: Sequence[dict[str, Any]] = (),
        tool_executor: ToolExecutor | None = None,
    ) -> TutorAnswer:
        self.histories.append(list(history))
        self.passages_seen.append(list(passages))
        lower = question.lower()

        if tool_executor is not None:
            if "kozi" in lower or "bure" in lower or "kulipia" in lower:
                guide = json.loads(await tool_executor("get_platform_guide", {"topic": "all"}))
                courses = json.loads(await tool_executor("search_platform_courses", {}))
                self.tool_outputs.append(("get_platform_guide", guide))
                self.tool_outputs.append(("search_platform_courses", courses))
                return TutorAnswer(
                    text=(
                        f"Kua Kidijitali ina kozi {courses['free_count']} za bure na "
                        f"{courses['paid_count']} za kulipia."
                    )
                )
            if "maendeleo" in lower or "progress" in lower or "mtihani" in lower:
                prog = json.loads(await tool_executor("get_my_learning_progress", {}))
                assess = json.loads(await tool_executor("get_my_assessments_and_grades", {}))
                pay = json.loads(await tool_executor("get_my_access_and_payments", {}))
                self.tool_outputs.append(("get_my_learning_progress", prog))
                self.tool_outputs.append(("get_my_assessments_and_grades", assess))
                self.tool_outputs.append(("get_my_access_and_payments", pay))
                return TutorAnswer(text="Haya ni maendeleo yako na majaribio yako.")
            if "nipime" in lower or "quiz" in lower or "mazoezi" in lower:
                found = json.loads(
                    await tool_executor("search_my_unlocked_lessons", {"query": question})
                )
                self.tool_outputs.append(("search_my_unlocked_lessons", found))
                return TutorAnswer(
                    text="Swali la mazoezi (si la alama rasmi): Eleza maana ya bajeti ya biashara."
                )

        if passages:
            return TutorAnswer(text=f"Jibu kutoka [1]: {passages[0].title}", cited={0})
        return TutorAnswer(text="Karibu KUA AI!")


@pytest.fixture
def kua_ai(client: AsyncClient, test_settings: Settings) -> tuple[FakeEmbeddings, FakeKuaAgent]:
    embeddings, agent = FakeEmbeddings(), FakeKuaAgent()
    test_settings.ai_min_similarity = 0.05
    overrides = client._transport.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_embedding_provider] = lambda: embeddings
    overrides[get_chat_provider] = lambda: agent
    return embeddings, agent


async def test_kua_ai_onboarding_free_and_paid_catalogue_hides_drafts(
    client: AsyncClient, people: dict[str, Person], kua_ai: tuple[FakeEmbeddings, FakeKuaAgent]
) -> None:
    _embeddings, agent = kua_ai
    staff, learner = people["tutor"], people["learner"]

    free_v, _ = await course_with_texts(
        client, staff, "Biashara Bure", ["Somo la bure."], access_type="free", price_tzs=0
    )
    paid_v, _ = await course_with_texts(
        client,
        staff,
        "Masoko Pro",
        ["Siri ya masoko ya kulipia."],
        access_type="paid",
        price_tzs=15000,
    )
    await create_course(client, staff, title="Kozi ya Rasimu")  # draft must never appear

    res = ok(await ask(client, learner, "Habari KUA AI, mnazo kozi gani za bure na za kulipia?"))
    assert "kozi 1 za bure na 1 za kulipia" in res["answer"]
    assert res["conversation_id"]
    action_kinds = {a["kind"] for a in res["suggested_actions"]}
    assert action_kinds == {"enroll", "buy"}

    courses_payload = dict(agent.tool_outputs)["search_platform_courses"]
    returned_ids = {c["version_id"] for c in courses_payload["matching_courses"]}
    assert returned_ids == {free_v["id"], paid_v["id"]}
    assert "Rasimu" not in json.dumps(courses_payload)
    assert "Siri ya masoko" not in json.dumps(courses_payload)


async def test_kua_ai_progress_assessments_and_never_exposes_correct_answers(
    client: AsyncClient, people: dict[str, Person], kua_ai: tuple[FakeEmbeddings, FakeKuaAgent]
) -> None:
    _embeddings, agent = kua_ai
    staff, learner = people["tutor"], people["learner"]

    version, units = await course_with_texts(client, staff, "Uhasibu", ["Somo 1.", "Somo 2."])
    await add_assessment(client, staff, units[0]["id"], mcq(required=True, pass_mark=50))
    await enroll(client, learner, version["id"])

    ok(await ask(client, learner, "Maendeleo yangu yakoje na nina mtihani gani?"))

    outputs = dict(agent.tool_outputs)
    prog = outputs["get_my_learning_progress"]["enrollments"][0]
    assert prog["course_title"] == "Uhasibu"
    assert prog["progress_percent"] == 0.0
    assert prog["units"][0]["locked"] is False
    assert prog["units"][0]["unmet_required_assessments_count"] == 1
    assert prog["units"][1]["locked"] is True

    assess_json = json.dumps(outputs["get_my_assessments_and_grades"])
    assert "Jaribio la Excel" in assess_json
    assert "correct_option_ids" not in assess_json
    assert '"correct"' not in assess_json


async def test_kua_ai_indexes_pdf_lessons_and_runs_ungraded_practice_quiz(
    client: AsyncClient, people: dict[str, Person], kua_ai: tuple[FakeEmbeddings, FakeKuaAgent]
) -> None:
    _embeddings, agent = kua_ai
    staff, learner = people["tutor"], people["learner"]

    pdf_bytes = make_text_pdf_bytes(
        "Bajeti ya biashara husaidia kupanga mapato na matumizi kila mwezi."
    )
    uploaded = ok(await upload(client, staff, "resource", pdf_bytes, "bajeti.pdf"), 201)

    version = await create_course(client, staff, title="Fedha za Biashara")
    unit = await add_unit(client, staff, version["id"], "Bajeti")
    resource = ok(
        await client.post(
            f"{API}/units/{unit['id']}/resources",
            json={"type": "pdf", "title": "Mwongozo wa Bajeti", "file_id": uploaded["id"]},
            headers=staff.headers,
        ),
        201,
    )
    ok(await client.post(f"{API}/versions/{version['id']}/publish", headers=staff.headers))
    await reindex(client, staff, version["id"])

    idx_status = ok(
        await client.get(f"{API}/versions/{version['id']}/knowledge-status", headers=staff.headers)
    )
    assert idx_status["status"] == "ready"
    assert idx_status["ready_count"] >= 1
    assert idx_status["failed_count"] == 0

    await enroll(client, learner, version["id"])
    quiz_reply = ok(
        await ask(
            client,
            learner,
            "Nipime kwa maswali ya mazoezi kuhusu bajeti ya biashara mapato matumizi",
            version_id=version["id"],
        )
    )
    assert "mazoezi" in quiz_reply["answer"].lower()
    assert [s["resource_id"] for s in quiz_reply["sources"]] == [resource["id"]]

    # Ungraded practice quiz never creates official assessments or submissions.
    official = ok(
        await client.get(f"{API}/units/{unit['id']}/assessments", headers=learner.headers)
    )
    assert official == []
    subs = ok(await client.get(f"{API}/me/submissions", headers=learner.headers))
    assert subs["total"] == 0
    assert any(name == "search_my_unlocked_lessons" for name, _ in agent.tool_outputs)


async def test_kua_ai_conversations_persist_and_enforce_owner_isolation(
    client: AsyncClient, people: dict[str, Person], kua_ai: tuple[FakeEmbeddings, FakeKuaAgent]
) -> None:
    _embeddings, agent = kua_ai
    learner, learner2 = people["learner"], people["learner2"]

    first = ok(await ask(client, learner, "Habari KUA AI, ninaanzaje kujifunza?"))
    conv_id = first["conversation_id"]
    assert agent.histories[-1] == []

    second = ok(
        await ask(
            client,
            learner,
            "Asante, nipendekezee kozi za bure.",
            conversation_id=conv_id,
        )
    )
    assert second["conversation_id"] == conv_id
    assert len(agent.histories[-1]) == 2  # user + assistant from turn 1

    listed = ok(await client.get(f"{API}/ai/conversations", headers=learner.headers))
    assert [item["id"] for item in listed["items"]] == [conv_id]

    detail = ok(await client.get(f"{API}/ai/conversations/{conv_id}", headers=learner.headers))
    assert len(detail["messages"]) == 4

    # Another learner cannot read, continue, or delete this conversation (404: no probing).
    assert (
        await client.get(f"{API}/ai/conversations/{conv_id}", headers=learner2.headers)
    ).status_code == 404
    assert (await ask(client, learner2, "Habari", conversation_id=conv_id)).status_code == 404
    assert (
        await client.delete(f"{API}/ai/conversations/{conv_id}", headers=learner2.headers)
    ).status_code == 404

    ok(await client.delete(f"{API}/ai/conversations/{conv_id}", headers=learner.headers), 204)
    assert (
        await client.get(f"{API}/ai/conversations/{conv_id}", headers=learner.headers)
    ).status_code == 404


async def test_openrouter_adapters_tool_calling_embeddings_and_missing_key() -> None:
    empty_settings = Settings(ai_provider="openrouter", openrouter_api_key="")
    with pytest.raises(AIUnavailableError):
        await OpenRouterChat(empty_settings).respond(question="Habari")
    with pytest.raises(AIUnavailableError):
        await OpenRouterEmbeddings(empty_settings).embed(["hi"], input_type="query")

    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        if request.url.path.endswith("/embeddings"):
            return httpx.Response(200, json={"data": [{"index": 0, "embedding": [0.5, 0.5]}]})
        call_count += 1
        if call_count == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "get_platform_guide",
                                            "arguments": '{"topic": "payments"}',
                                        },
                                    }
                                ],
                            }
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "Unalipia kupitia Snippe [1].",
                        }
                    }
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    cfg = Settings(
        ai_provider="openrouter",
        openrouter_api_key="sk-or-test-key",
        openrouter_model="google/gemma-4-31b-it:free",
        openrouter_embedding_model="baai/bge-m3",
    )

    vecs = await OpenRouterEmbeddings(cfg, transport=transport).embed(["test"], input_type="query")
    assert vecs == [[0.5, 0.5]]

    executed: list[tuple[str, dict[str, Any]]] = []

    async def fake_exec(name: str, args: dict[str, Any]) -> str:
        executed.append((name, args))
        return json.dumps({"ok": True})

    reply = await OpenRouterChat(cfg, transport=transport).respond(
        question="Malipo yakoje?",
        passages=[Passage(title="Malipo", text="Snippe M-Pesa")],
        tools=[{"type": "function", "function": {"name": "get_platform_guide", "parameters": {}}}],
        tool_executor=fake_exec,
    )
    assert executed == [("get_platform_guide", {"topic": "payments"})]
    assert reply.text == "Unalipia kupitia Snippe [1]."
    assert reply.cited == {0}


async def test_openrouter_chat_falls_back_when_the_model_is_retired() -> None:
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        model = json.loads(request.content)["model"]
        asked.append(model)
        if model == "vendor/retired:free":
            return httpx.Response(404, json={"error": {"message": "No endpoints found"}})
        return httpx.Response(
            200, json={"choices": [{"message": {"role": "assistant", "content": "Karibu."}}]}
        )

    cfg = Settings(
        ai_provider="openrouter",
        openrouter_api_key="sk-or-test-key",
        openrouter_model="vendor/retired:free",
        openrouter_fallback_model="openrouter/free",
    )
    reply = await OpenRouterChat(cfg, transport=httpx.MockTransport(handler)).respond(
        question="Habari"
    )
    assert reply.text == "Karibu."
    assert asked == ["vendor/retired:free", "openrouter/free"]

    # A bad key (401) is not retried, and with no fallback the first failure is final.
    asked.clear()
    denied = httpx.MockTransport(lambda request: httpx.Response(401, json={}))
    with pytest.raises(AIUnavailableError):
        await OpenRouterChat(cfg, transport=denied).respond(question="Habari")
    no_fallback = cfg.model_copy(update={"openrouter_fallback_model": ""})
    with pytest.raises(AIUnavailableError):
        await OpenRouterChat(no_fallback, transport=httpx.MockTransport(handler)).respond(
            question="Habari"
        )
    assert asked == ["vendor/retired:free"]
