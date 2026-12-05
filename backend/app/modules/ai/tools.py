"""KUA AI actor-scoped read-only tools and PDF text extraction.

Security invariants (SECURITY.md §6, CLAUDE.md rule 6):
- Every tool is bound to `actor` in Python; the LLM can never supply a `user_id` or `learner_id`.
- Public catalogue tools query `PUBLISHED` latest editions only (never drafts, archived unowned
  editions, or protected lesson content).
- Assessment tools never select `Option.correct` or draft `Review` records.
- Lesson search filters `KnowledgeChunk` strictly to `actor`'s entitled versions & unlocked units.
- No tool mutates database state (KUA AI never unlocks content or creates official assessments).
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import ActorProtocol, UserRole
from app.modules.assessments.repository import assessments_in_units
from app.modules.content.models import Unit
from app.modules.courses.models import AccessType, CourseVersion, VersionStatus
from app.modules.courses.service import CourseService
from app.modules.grading.policy import outcomes_for, unmet_required_assessments
from app.modules.payments.models import Payment
from app.modules.progress.models import Enrollment
from app.modules.progress.service import enrollment_dtos, unit_states

PLATFORM_GUIDE: dict[str, Any] = {
    "platform_name": "Kua Kidijitali",
    "organization": "JSmart DigiTech",
    "mission": (
        "Jukwaa la kujifunza ujuzi wa kidijitali kwa Kiswahili kwa wajasiriamali wa Tanzania."
    ),
    "access_and_pricing": {
        "free_courses": (
            "Kozi za bure unajiunga mara moja kupitia kitufe cha Jiunge Bure bila malipo."
        ),
        "paid_courses": (
            "Kozi za kulipia zina bei ya TZS (angalau TZS 500). Unalipia mara moja tu kwa toleo "
            "(edition) husika kupitia Snippe (M-Pesa, Airtel Money, Mixx by Yas, Halotel, "
            "Visa/Mastercard au QR) na unapata umiliki wa kudumu wa toleo hilo."
        ),
        "payment_verification": (
            "Ufikiaji wa kozi ya kulipia hufunguliwa mara tu malipo yanapothibitishwa na Snippe "
            "kwenye seva (sio kwa kurudi tu kutoka ukurasa wa malipo)."
        ),
    },
    "learning_and_progress": {
        "structures": (
            "Kozi za standalone zina somo (unit) moja; kozi za modular zina masomo yanayofunguka "
            "kwa mpangilio baada ya kukamilisha masomo ya lazima yaliyotangulia."
        ),
        "optional_work": "Masomo na mazoezi ya hiari (optional) hayazuii kuendelea na kozi.",
        "content_types": (
            "Masomo yanaweza kuwa video za YouTube, PDF, maandishi, viungo vya Google Drive, "
            "zana za nje (Canva, Office, Google Workspace), na mitihani/kazi za vitendo."
        ),
    },
    "assessments_and_grades": {
        "attempt_rule": (
            "Alama bora zaidi (best graded attempt) ndiyo inayohesabiwa kwenye kozi (D1)."
        ),
        "pass_to_progress": (
            "Kazi au jaribio la lazima lenye alama ya kufaulu huzuia kukamilisha somo hadi ufaulu "
            "au majaribio/muda wa mwisho uishe (D2)."
        ),
        "course_grade": (
            "Wastani wa alama za mitihani iliyopimwa (equal-weight mean); kazi zisizo na alama "
            "au zinazosubiri kusahihishwa hazipunguzi wastani."
        ),
        "practice_quizzes": (
            "KUA AI inaweza kukupima kwa maswali ya mazoezi ndani ya mazungumzo ili kujinoa, "
            "lakini maswali hayo hayabadilishi alama rasmi wala kufungua masomo."
        ),
    },
}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_platform_guide",
            "description": (
                "Return official Kua Kidijitali platform information: how enrolment, free vs paid "
                "courses, Snippe payments (M-Pesa/Airtel/card/QR), sequential locks, grading, "
                "and learning workflows work."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {
                        "type": "string",
                        "description": (
                            "Optional topic focus: access, payments, progress, grading, or all."
                        ),
                    }
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_platform_courses",
            "description": (
                "Search and list published courses on Kua Kidijitali (public metadata only: title, "
                "description, free/paid, price_tzs, tags, unit outline, and whether the learner "
                "already owns each course). Use this to compare free and paid courses or "
                "recommend courses."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "access_type": {
                        "type": "string",
                        "enum": ["free", "paid"],
                        "description": "Filter by free or paid courses.",
                    },
                    "max_price_tzs": {
                        "type": "integer",
                        "minimum": 0,
                        "description": "Maximum price in TZS.",
                    },
                    "tag": {
                        "type": "string",
                        "description": "Optional tag keyword (e.g. excel, biashara, canva).",
                    },
                    "query": {
                        "type": "string",
                        "description": (
                            "Optional search keyword matching title, description, or tags."
                        ),
                    },
                    "only_unowned": {
                        "type": "boolean",
                        "description": (
                            "When true, return only courses the learner does not yet own."
                        ),
                    },
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_my_learning_progress",
            "description": (
                "Get the authenticated learner's enrolled courses, progress percentage, overall "
                "grade percentage, unlocked/locked units, and any required assessments blocking "
                "unit completion."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "version_id": {
                        "type": "string",
                        "description": "Optional UUID of a specific enrolled course version.",
                    }
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_my_assessments_and_grades",
            "description": (
                "Get the authenticated learner's assessments, deadlines, remaining attempts, "
                "best scores, pass marks, and pending reviews across their enrolled courses "
                "(never includes correct MCQ answers)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "version_id": {
                        "type": "string",
                        "description": "Optional UUID of a specific enrolled course version.",
                    }
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_my_access_and_payments",
            "description": (
                "Check the authenticated learner's course ownership and recent Snippe payment "
                "statuses (pending, succeeded, failed, cancelled) to guide them on access."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "version_id": {
                        "type": "string",
                        "description": "Optional UUID of a specific course version.",
                    }
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_my_unlocked_lessons",
            "description": (
                "Search inside the authenticated learner's entitled and unlocked lesson content "
                "(text lessons, PDFs, and YouTube/Drive transcripts) to answer study questions "
                "or create ungraded practice quiz questions grounded strictly in their lessons."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Topic or question to search in the learner's unlocked lessons."
                        ),
                    }
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
]


def extract_pdf_text(path: Path, *, max_pages: int = 80, max_chars: int = 120_000) -> str | None:
    """Safely extract readable text from a PDF resource file; returns None if unreadable/empty."""
    if not path.is_file():
        return None
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            return None
        parts: list[str] = []
        total_chars = 0
        for page in reader.pages[:max_pages]:
            text = (page.extract_text() or "").strip()
            if not text:
                continue
            remaining = max_chars - total_chars
            if remaining <= 0:
                break
            snippet = text[:remaining]
            parts.append(snippet)
            total_chars += len(snippet)
        joined = "\n\n".join(parts).strip()
        return joined or None
    except Exception:
        return None


def _parse_optional_uuid(raw: Any) -> uuid.UUID | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        return uuid.UUID(raw.strip())
    except ValueError:
        return None


class KuaAIToolkit:
    """Actor-scoped read-only tool executor for KUA AI."""

    def __init__(
        self,
        *,
        db: AsyncSession,
        actor: ActorProtocol,
        courses: CourseService,
        search_lessons: Callable[[str], Awaitable[list[dict[str, Any]]]],
        scoped_version_id: uuid.UUID | None = None,
    ) -> None:
        self.db = db
        self.actor = actor
        self.courses = courses
        self._search_lessons = search_lessons
        self._scoped_version_id = scoped_version_id

    async def execute(self, name: str, arguments: dict[str, Any]) -> str:
        handlers: dict[str, Callable[[dict[str, Any]], Awaitable[Any]]] = {
            "get_platform_guide": self._get_platform_guide,
            "search_platform_courses": self._search_platform_courses,
            "get_my_learning_progress": self._get_my_learning_progress,
            "get_my_assessments_and_grades": self._get_my_assessments_and_grades,
            "get_my_access_and_payments": self._get_my_access_and_payments,
            "search_my_unlocked_lessons": self._tool_search_lessons,
        }
        handler = handlers.get(name)
        if handler is None:
            return json.dumps({"error": f"Unknown tool: {name}"}, ensure_ascii=False)
        result = await handler(arguments or {})
        return json.dumps(result, ensure_ascii=False, default=str)

    async def _get_platform_guide(self, arguments: dict[str, Any]) -> dict[str, Any]:
        topic = str(arguments.get("topic") or "all").strip().lower()
        if topic in ("access", "payments", "pricing"):
            return {
                "platform_name": PLATFORM_GUIDE["platform_name"],
                "access_and_pricing": PLATFORM_GUIDE["access_and_pricing"],
            }
        if topic in ("progress", "learning", "locks"):
            return {
                "platform_name": PLATFORM_GUIDE["platform_name"],
                "learning_and_progress": PLATFORM_GUIDE["learning_and_progress"],
            }
        if topic in ("grading", "assessments", "quiz"):
            return {
                "platform_name": PLATFORM_GUIDE["platform_name"],
                "assessments_and_grades": PLATFORM_GUIDE["assessments_and_grades"],
            }
        return PLATFORM_GUIDE

    async def _search_platform_courses(self, arguments: dict[str, Any]) -> dict[str, Any]:
        latest = (
            select(
                CourseVersion.course_id,
                func.max(CourseVersion.version_number).label("number"),
            )
            .where(CourseVersion.status == VersionStatus.PUBLISHED)
            .group_by(CourseVersion.course_id)
            .subquery()
        )
        rows = await self.db.execute(
            select(CourseVersion)
            .join(
                latest,
                (CourseVersion.course_id == latest.c.course_id)
                & (CourseVersion.version_number == latest.c.number),
            )
            .order_by(CourseVersion.published_at.desc(), CourseVersion.id)
        )
        versions = list(rows.scalars().all())
        summaries = await self.courses.summaries(versions, self.actor)

        access_filter = arguments.get("access_type")
        max_price = arguments.get("max_price_tzs")
        tag_filter = str(arguments.get("tag") or "").strip().lower()
        query_filter = str(arguments.get("query") or "").strip().lower()
        only_unowned = bool(arguments.get("only_unowned", False))

        filtered = []
        for item in summaries:
            if access_filter in (AccessType.FREE.value, AccessType.PAID.value):
                if item.access_type.value != access_filter:
                    continue
            if isinstance(max_price, int) and item.price_tzs > max_price:
                continue
            if only_unowned and item.owned:
                continue
            if tag_filter and not any(tag_filter in t.lower() for t in item.tags):
                continue
            if query_filter:
                haystack = " ".join(
                    [
                        item.title or "",
                        item.description or "",
                        " ".join(item.tags),
                        " ".join(u.title for u in item.public_outline),
                    ]
                ).lower()
                if query_filter not in haystack:
                    continue
            filtered.append(
                {
                    "version_id": str(item.id),
                    "title": item.title,
                    "description": (item.description or "")[:400],
                    "access_type": item.access_type.value,
                    "price_tzs": item.price_tzs,
                    "structure": item.structure.value,
                    "tags": item.tags,
                    "owned": item.owned,
                    "outline": [
                        {"position": u.position, "title": u.title} for u in item.public_outline[:12]
                    ],
                    "target_path": f"/versions/{item.id}",
                }
            )

        return {
            "total_published_courses": len(summaries),
            "free_count": sum(1 for item in summaries if item.access_type == AccessType.FREE),
            "paid_count": sum(1 for item in summaries if item.access_type == AccessType.PAID),
            "matching_courses": filtered[:15],
        }

    async def _get_my_learning_progress(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if self.actor.role != UserRole.LEARNER:
            return {"role": self.actor.role.value, "enrollments": [], "note": "Staff account."}

        target_version = (
            _parse_optional_uuid(arguments.get("version_id")) or self._scoped_version_id
        )
        stmt = select(Enrollment).where(Enrollment.learner_id == self.actor.id)
        if target_version is not None:
            stmt = stmt.where(Enrollment.version_id == target_version)
        enrollments = list(
            (await self.db.execute(stmt.order_by(Enrollment.enrolled_at.desc()))).scalars().all()
        )
        if not enrollments:
            return {"enrollments": [], "note": "Hujajiunga na kozi yoyote bado."}

        dtos = await enrollment_dtos(self.db, enrollments)
        versions = {
            v.id: v
            for v in (
                await self.db.execute(
                    select(CourseVersion).where(
                        CourseVersion.id.in_([item.version_id for item in enrollments])
                    )
                )
            )
            .scalars()
            .all()
        }

        items: list[dict[str, Any]] = []
        for enrollment, dto in zip(enrollments, dtos, strict=True):
            version = versions.get(enrollment.version_id)
            states = await unit_states(self.db, enrollment.version_id, enrollment)
            unit_details: list[dict[str, Any]] = []
            for state in states:
                unmet_ids = (
                    await unmet_required_assessments(self.db, self.actor.id, state.unit.id)
                    if not state.locked and not state.completed
                    else []
                )
                unit_details.append(
                    {
                        "unit_id": str(state.unit.id),
                        "position": state.unit.position,
                        "title": state.unit.title,
                        "required": state.unit.required,
                        "locked": state.locked,
                        "completed": state.completed,
                        "unmet_required_assessments_count": len(unmet_ids),
                    }
                )
            items.append(
                {
                    "version_id": str(enrollment.version_id),
                    "course_title": version.title if version else None,
                    "status": dto.status.value,
                    "progress_percent": dto.progress_percent,
                    "grade_percent": dto.grade_percent,
                    "units": unit_details,
                    "target_path": f"/versions/{enrollment.version_id}",
                }
            )
        return {"enrollments": items}

    async def _get_my_assessments_and_grades(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if self.actor.role != UserRole.LEARNER:
            return {"role": self.actor.role.value, "assessments": []}

        target_version = (
            _parse_optional_uuid(arguments.get("version_id")) or self._scoped_version_id
        )
        stmt = select(Enrollment).where(Enrollment.learner_id == self.actor.id)
        if target_version is not None:
            stmt = stmt.where(Enrollment.version_id == target_version)
        enrollments = list((await self.db.execute(stmt)).scalars().all())
        if not enrollments:
            return {"assessments": []}

        version_ids = [item.version_id for item in enrollments]
        unit_rows = list(
            (
                await self.db.execute(
                    select(Unit)
                    .where(Unit.version_id.in_(version_ids))
                    .order_by(Unit.version_id, Unit.position)
                )
            )
            .scalars()
            .all()
        )
        units_by_id = {u.id: u for u in unit_rows}
        assessments = await assessments_in_units(self.db, list(units_by_id))
        if not assessments:
            return {"assessments": []}

        outcomes = await outcomes_for(self.db, self.actor.id, assessments)
        locked_unit_ids: set[uuid.UUID] = set()
        for enrollment in enrollments:
            for state in await unit_states(self.db, enrollment.version_id, enrollment):
                if state.locked:
                    locked_unit_ids.add(state.unit.id)

        results: list[dict[str, Any]] = []
        for assessment in assessments:
            outcome = outcomes.get(assessment.id)
            if outcome is None:
                continue
            unit = units_by_id[assessment.unit_id]
            rev = outcome.revision
            results.append(
                {
                    "assessment_id": str(assessment.id),
                    "version_id": str(unit.version_id),
                    "unit_title": unit.title,
                    "title": rev.title,
                    "type": rev.type.value,
                    "required": rev.required,
                    "graded": rev.graded,
                    "pass_mark": float(rev.pass_mark) if rev.pass_mark is not None else None,
                    "deadline": rev.deadline.isoformat() if rev.deadline else None,
                    "locked": unit.id in locked_unit_ids,
                    "attempts_used": outcome.attempts_used,
                    "attempts_remaining": outcome.attempts_remaining,
                    "can_submit": outcome.can_submit and unit.id not in locked_unit_ids,
                    "best_score_percent": (
                        float(outcome.best_score) if outcome.best_score is not None else None
                    ),
                    "passed": outcome.passed,
                    "pending_review": outcome.pending_review,
                    "requirement_met": outcome.requirement_met,
                }
            )
        return {"assessments": results}

    async def _get_my_access_and_payments(self, arguments: dict[str, Any]) -> dict[str, Any]:
        if self.actor.role != UserRole.LEARNER:
            return {"role": self.actor.role.value, "payments": []}

        target_version = (
            _parse_optional_uuid(arguments.get("version_id")) or self._scoped_version_id
        )
        pay_stmt = select(Payment).where(Payment.learner_id == self.actor.id)
        if target_version is not None:
            pay_stmt = pay_stmt.where(Payment.version_id == target_version)
        payments = list(
            (await self.db.execute(pay_stmt.order_by(Payment.created_at.desc()).limit(10)))
            .scalars()
            .all()
        )
        enroll_stmt = select(Enrollment.version_id).where(Enrollment.learner_id == self.actor.id)
        owned_ids = {str(v_id) for v_id in (await self.db.execute(enroll_stmt)).scalars().all()}

        return {
            "owned_version_ids": sorted(owned_ids),
            "payments": [
                {
                    "payment_id": str(p.id),
                    "version_id": str(p.version_id),
                    "amount_tzs": p.amount_tzs,
                    "currency": p.currency,
                    "status": p.status.value,
                    "created_at": p.created_at.isoformat(),
                    "confirmed_at": p.confirmed_at.isoformat() if p.confirmed_at else None,
                }
                for p in payments
            ],
            "note": (
                "Ufikiaji wa kozi za kulipia hufunguliwa mara tu Snippe inapothibitisha malipo "
                "kwenye seva. Kama malipo ni pending, subiri uthibitisho au kamilisha malipo."
            ),
        }

    async def _tool_search_lessons(self, arguments: dict[str, Any]) -> dict[str, Any]:
        query = str(arguments.get("query") or "").strip()
        if not query:
            return {"passages": []}
        passages = await self._search_lessons(query)
        return {"passages": passages}
