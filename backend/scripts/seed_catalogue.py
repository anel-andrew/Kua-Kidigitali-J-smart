# ruff: noqa: E501
"""Load real courses from scripts/catalogue.local.json, a file that is NOT in git.

    cp scripts/catalogue.example.json scripts/catalogue.local.json    # then fill in the real courses
    python scripts/seed_demo.py                   # first: creates the demo admin and tutor
    python scripts/seed_catalogue.py              # creates or updates the courses as drafts
    python scripts/seed_catalogue.py --publish    # also publishes the ones marked complete, as free
    python scripts/seed_catalogue.py --prune      # also deletes units that are not in the file

The catalogue file holds lesson video IDs. Some of those videos are unlisted lessons of courses
that are sold, so the real file stays out of the repository; only the example is committed.
Lessons are YouTube links, played from YouTube; no video file is copied.

Goes through the API as the demo tutor, so every rule the API enforces applies. Local only.
Safe to re-run: draft courses are brought in line with the file, published ones are left alone.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
from seed_demo import TUTOR, Client, ensure_local, login

CATALOGUE = Path(__file__).parent / "catalogue.local.json"


def yt(video_id: str) -> str:
    return f"https://youtu.be/{video_id}"


async def sync(
    tutor: Client, course: dict, existing: dict | None, *, publish: bool, prune: bool
) -> str:
    title = course["title"]
    if existing and existing["status"] != "draft":
        return f"{title}: already {existing['status']}, left alone"
    version = existing or await tutor.call(
        "POST",
        "/courses",
        json={
            "title": title,
            "description": course["description"],
            "structure": course["structure"],
            "tags": course["tags"],
            "access_type": "free",  # placeholder until the team sets the real price
            "price_tzs": 0,
        },
    )
    vid = version["id"]
    wanted = [unit["title"] for unit in course["units"]]
    units = {u["title"]: u for u in await tutor.call("GET", f"/versions/{vid}/units")}
    for unit_title, unit in list(units.items()):
        if unit_title in wanted:
            continue
        if not prune:
            sys.exit(
                f'{title}: unit "{unit_title}" is not in the catalogue file. Re-run with --prune to delete it.'
            )
        else:
            await tutor.call("DELETE", f"/units/{unit['id']}", ok=(204,))
            del units[unit_title]
    for spec in course["units"]:
        unit_title = spec["title"]
        unit = units.get(unit_title) or await tutor.call(
            "POST", f"/versions/{vid}/units", json={"title": unit_title}
        )
        units[unit_title] = unit
        have = {r["url"] for r in await tutor.call("GET", f"/units/{unit['id']}/resources")}
        for lesson in spec["lessons"]:
            if yt(lesson["youtube_id"]) not in have:
                await tutor.call(
                    "POST",
                    f"/units/{unit['id']}/resources",
                    json={
                        "type": "youtube",
                        "title": lesson["title"],
                        "url": yt(lesson["youtube_id"]),
                    },
                )
    for position, unit_title in enumerate(wanted, start=1):
        await tutor.call("PATCH", f"/units/{units[unit_title]['id']}", json={"position": position})

    last = units[wanted[-1]]
    have = {a["title"] for a in await tutor.call("GET", f"/units/{last['id']}/assessments")}
    if (mcq := course.get("final_mcq")) and mcq["title"] not in have:
        await tutor.call(
            "POST",
            f"/units/{last['id']}/assessments",
            json={
                "type": "mcq",
                "title": mcq["title"],
                "required": True,
                "questions": [
                    {
                        "text": text,
                        "points": 1,
                        "options": [{"text": o, "correct": c} for o, c in opts],
                    }
                    for text, opts in mcq["questions"]
                ],
            },
        )
    if (practical := course.get("final_practical")) and practical["title"] not in have:
        await tutor.call(
            "POST",
            f"/units/{last['id']}/assessments",
            json={
                "type": "practical",
                "title": practical["title"],
                "instructions": practical["instructions"],
                "required": True,
                "graded": True,
                "review_required": True,
                "notify_tutor": True,
            },
        )

    lessons = sum(len(unit["lessons"]) for unit in course["units"])
    missing = sum(1 for unit in course["units"] if not unit["lessons"])
    state = "draft"
    if publish and course["complete"]:
        await tutor.call("POST", f"/versions/{vid}/publish")
        state = "published (free)"
    return f"{title}: {state}, {len(wanted)} units, {lessons} videos" + (
        f", {missing} units still need a video" if missing else ""
    )


async def main() -> None:
    ensure_local()
    if not CATALOGUE.exists():
        sys.exit(f"{CATALOGUE.name} not found. Copy catalogue.example.json to it and fill it in.")
    courses = json.loads(CATALOGUE.read_text(encoding="utf-8"))["courses"]
    publish, prune = "--publish" in sys.argv, "--prune" in sys.argv
    async with httpx.AsyncClient(timeout=30) as http:
        tutor = await login(http, TUTOR[1])
        listing = await tutor.call("GET", "/staff/courses", params={"page_size": 100})
        by_title = {item["title"]: item for item in listing["items"]}
        for course in courses:
            print(
                await sync(
                    tutor, course, by_title.get(course["title"]), publish=publish, prune=prune
                )
            )


if __name__ == "__main__":
    asyncio.run(main())
