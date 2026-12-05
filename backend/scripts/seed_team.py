"""Idempotent seed script for Timu ya Kua Kidijitali (`team_members`).

Run from `backend/`:
    .venv/Scripts/python.exe scripts/seed_team.py
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.database import models as _models  # noqa: E402, F401
from app.database.session import engine_kwargs_for  # noqa: E402
from app.modules.team.models import TeamMember  # noqa: E402

TEAM_MEMBERS: list[dict[str, object]] = [
    {"name": "Johanitha Jeremiah", "title": "Timu ya Kua Kidijitali", "position": 1},
    {"name": "Anel Tem", "title": "Timu ya Kua Kidijitali", "position": 2},
    {"name": "Brian Kachocho", "title": "Timu ya Kua Kidijitali", "position": 3},
    {"name": "Charles Mwita", "title": "Timu ya Kua Kidijitali", "position": 4},
    {"name": "Casto Malimali", "title": "Timu ya Kua Kidijitali", "position": 5},
]


def seed_team() -> None:
    settings = get_settings()
    engine = create_engine(settings.database_url, **engine_kwargs_for(settings.database_url))

    with Session(engine) as session:
        created = 0
        skipped = 0
        for spec in TEAM_MEMBERS:
            name = str(spec["name"])
            existing = (
                session.execute(select(TeamMember).where(TeamMember.name == name)).scalars().first()
            )
            if existing is not None:
                skipped += 1
                print(f"SKIP (exists): {name}")
                continue
            session.add(
                TeamMember(
                    name=name,
                    title=str(spec["title"]),
                    position=int(spec["position"]),  # type: ignore[arg-type]
                    active=True,
                )
            )
            created += 1
            print(f"CREATED: {name}")
        session.commit()
        print(f"Done: {created} created, {skipped} already present.")
    engine.dispose()


if __name__ == "__main__":
    seed_team()
