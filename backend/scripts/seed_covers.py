"""Give each course a cover photo from scripts/assets/covers (credits in CREDITS.md there).

    python scripts/seed_covers.py    # after seed_demo.py and seed_catalogue.py; API must be running

Uploads each photo through the API as the demo tutor and sets it as the course thumbnail.
Local only. Safe to re-run: a course that already has a thumbnail is skipped unless --force.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import httpx
from seed_demo import TUTOR, ensure_local, login

COVERS = Path(__file__).parent / "assets" / "covers"
# Course title starts with -> photo file.
BY_TITLE = {
    "Graphic Design": "graphic-design.jpg",
    "Digital Marketing": "digital-marketing.jpg",
    "Kuweka Malengo": "goals.jpg",
    "Kutambua Fursa": "business-ideas.jpg",
    "Artificial Intelligence": "ai.jpg",
    "Uza kwa WhatsApp": "whatsapp.jpg",
    "Pokea malipo": "payments.jpg",
    "Matangazo ya Instagram": "instagram.jpg",
}


async def main() -> None:
    ensure_local()
    force = "--force" in sys.argv
    async with httpx.AsyncClient(timeout=60) as http:
        tutor = await login(http, TUTOR[1])
        listing = await tutor.call("GET", "/staff/courses", params={"page_size": 100})
        for version in listing["items"]:
            title = version["title"] or ""
            name = next((f for start, f in BY_TITLE.items() if title.startswith(start)), None)
            if name is None:
                print(f"{title}: no photo assigned")
                continue
            if version["thumbnail_file_id"] and not force:
                print(f"{title}: already has a cover, skipped")
                continue
            if version["status"] == "archived":
                print(f"{title}: archived, skipped")
                continue
            with (COVERS / name).open("rb") as handle:
                uploaded = await tutor.call(
                    "POST",
                    "/files",
                    files={"file": (name, handle, "image/jpeg")},
                    data={"purpose": "thumbnail"},
                )
            await tutor.call(
                "PATCH", f"/versions/{version['id']}", json={"thumbnail_file_id": uploaded["id"]}
            )
            print(f"{title}: cover set to {name}")


if __name__ == "__main__":
    asyncio.run(main())
