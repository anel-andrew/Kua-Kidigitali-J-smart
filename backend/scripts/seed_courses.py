"""Idempotent seed script for Kua Kidijitali's 4 launch courses on Neon / PostgreSQL.

Run from `backend/`:
    .venv/Scripts/python.exe scripts/seed_courses.py
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.permissions import UserRole  # noqa: E402
from app.database import models as _models  # noqa: E402, F401
from app.database.base import utc_now  # noqa: E402
from app.database.session import engine_kwargs_for  # noqa: E402
from app.modules.assessments.models import (  # noqa: E402
    Assessment,
    AssessmentRevision,
    AssessmentType,
    Option,
    Question,
)
from app.modules.auth.models import User  # noqa: E402
from app.modules.content.models import Resource, ResourceType, Unit  # noqa: E402
from app.modules.courses.models import (  # noqa: E402
    AccessType,
    Course,
    CourseVersion,
    VersionStatus,
    VersionStructure,
)

COURSES_DATA: list[dict[str, Any]] = [
    {
        "title": "Graphic Design (Usanifu wa Picha) Kwa Kutumia Smartphone",
        "description": (
            "Biashara yako ili ikue inahitaji matangazo mazuri yaliyobuniwa vizuri. Katika kozi "
            "hii ya vitendo, utajifunza jinsi ya kutumia simu yako ya mkononi kubuni matangazo "
            "(posters) yenye mvuto, nembo (logo), kadi za biashara, na kusafisha picha za bidhaa "
            "zako ili zivutie wateja na kuongeza mauzo mtandaoni."
        ),
        "tags": ["graphic design", "smartphone", "biashara", "matangazo", "canva"],
        "structure": VersionStructure.MODULAR,
        "access_type": AccessType.PAID,
        "price_tzs": 25000,
        "units": [
            {
                "title": "Moduli ya 1: Utangulizi, umuhimu na wigo (scope) za Graphic Design",
                "price_tzs": 5000,
                "youtube_url": "https://youtu.be/O_GcEuNxtF4",
                "transcript": (
                    "Utangulizi wa Graphic Design: umuhimu wa usanifu wa picha katika kukuza "
                    "biashara na wigo wake kama nembo (logo), mabango ya matangazo (posters), "
                    "kadi za biashara, na vifungashio."
                ),
            },
            {
                "title": "Moduli ya 2: Sheria za kitaalamu za Graphic Design",
                "price_tzs": 5000,
                "youtube_url": "https://youtu.be/EtHVtRkw-bE",
                "transcript": (
                    "Sheria kuu za kitaalamu za Graphic Design: mpangilio mzuri na usawa "
                    "(Alignment & Balance), utofautishaji wa maandishi na mandhari (Contrast), "
                    "nafasi ya kupumua (White Space), na matumizi sahihi ya rangi na fonti chache."
                ),
            },
            {
                "title": "Moduli ya 3: Namna ya kupangilia maandishi (typography) na picha",
                "price_tzs": 5000,
                "youtube_url": "https://youtu.be/_NE5o3Er32c",
                "transcript": (
                    "Mpangilio wa maandishi (typography) na picha: hakikisha maandishi yana "
                    "ukubwa unaosomeka haraka na rangi inayotofautiana wazi na mandhari."
                ),
            },
            {
                "title": (
                    "Moduli ya 4: Namna ya kuweka picha tofauti tofauti na alama (icons) "
                    "kwenye design yako"
                ),
                "price_tzs": 5000,
                "youtube_url": "https://youtu.be/Dw3CB55DIyU",
                "transcript": (
                    "Kuchanganya picha za bidhaa na alama (icons) kwa uwiano mzuri ili tangazo "
                    "liwe safi, rahisi kueleweka, na la kitaalamu."
                ),
            },
            {
                "title": (
                    "Moduli ya 5: Namna ya kutengeneza mandhari (background) nzuri inayoendana "
                    "na chapa (brand) yako"
                ),
                "price_tzs": 5000,
                "youtube_url": "https://youtu.be/zPW84OOjjns",
                "transcript": (
                    "Kubuni mandhari (background) inayolingana na rangi za chapa (brand) yako "
                    "bila kuficha maandishi au bidhaa."
                ),
            },
            {
                "title": "Moduli ya 6: Kutengeneza poster, quote, na content carousel",
                "price_tzs": 5000,
                "youtube_url": "https://youtu.be/zPW84OOjjns",
                "transcript": (
                    "Hatua za kubuni mabango ya matangazo (posters), nukuu (quotes), na maudhui "
                    "ya slaidi (content carousel) kwa ajili ya mitandao ya kijamii."
                ),
            },
            {
                "title": "Moduli ya 7: Kutengeneza business card ndani ya dakika 3",
                "price_tzs": 5000,
                "youtube_url": "https://youtu.be/eh5s-8McXV0?si=8N1WlqcFPwMZu9oC",
                "transcript": (
                    "Jinsi ya kubuni kadi ya biashara (business card) ya kitaalamu haraka kwa "
                    "kutumia simu yako ya mkononi."
                ),
                "assessments": [
                    {
                        "type": AssessmentType.MCQ,
                        "title": "Zoezi la Mwisho wa Kozi (Final Assessment - Maswali)",
                        "instructions": "Jibu maswali yote matatu ili kupima uelewa wako wa kozi.",
                        "required": True,
                        "graded": True,
                        "pass_mark": Decimal("60.00"),
                        "max_attempts": 3,
                        "questions": [
                            {
                                "text": "Zifuatazo ni sheria za kudesign kitaalamu isipokuwa:",
                                "points": Decimal("10.00"),
                                "options": [
                                    ("Mpangilio mzuri na usawa (Alignment & Balance)", False),
                                    (
                                        "Kutumia rangi 10 tofauti na fonti 6 kwenye tangazo moja",
                                        True,
                                    ),
                                    (
                                        "Utofautishaji wa maandishi na mandhari (Contrast)",
                                        False,
                                    ),
                                    ("Kuacha nafasi ya kupumua (White Space)", False),
                                ],
                            },
                            {
                                "text": (
                                    "Baadhi ya wigo (scope) za Graphic Design ni zipi? "
                                    "(Chagua zinazohusika):"
                                ),
                                "points": Decimal("10.00"),
                                "options": [
                                    (
                                        "Kubuni nembo (Logo) na utambulisho wa biashara (Branding)",
                                        True,
                                    ),
                                    (
                                        "Kutengeneza mabango ya matangazo (Posters & Flyers) na "
                                        "Social Media Content",
                                        True,
                                    ),
                                    (
                                        "Kubuni kadi za biashara (Business Cards) na vifungashio "
                                        "(Packaging)",
                                        True,
                                    ),
                                    (
                                        "Kutengeneza mfumo wa hifadhidata (Database) na usalama "
                                        "wa mitandao",
                                        False,
                                    ),
                                ],
                            },
                            {
                                "text": (
                                    "Ni jambo gani muhimu zaidi unapotumia maandishi "
                                    "(typography) na mandhari (background) kwenye tangazo la "
                                    "kibiashara?"
                                ),
                                "points": Decimal("10.00"),
                                "options": [
                                    (
                                        "Maandishi yafanane rangi na background ili yaonekane "
                                        "vizuri",
                                        False,
                                    ),
                                    (
                                        "Maandishi yawe na ukubwa unaosomeka haraka na rangi "
                                        "inayotofautiana na background",
                                        True,
                                    ),
                                    (
                                        "Kujitahidi kuweka maneno mengi sana kwenye tangazo zima "
                                        "ili ujaze tangazo na ili ueleweke vizuri",
                                        False,
                                    ),
                                ],
                            },
                        ],
                    },
                    {
                        "type": AssessmentType.PRACTICAL,
                        "title": "Sehemu ya 4: Zoezi la Vitendo (File Upload)",
                        "instructions": (
                            "Kamilisha miradi ifuatayo kwa kutumia ujuzi uliojifunza kwenye kozi "
                            "hii. Hakikisha unatumia jina la biashara yako (au majina yako), logo "
                            "yako, rangi za chapa (brand) yako, na taarifa zako sahihi:\n"
                            "1. Mabango ya matangazo (Posters) 2\n"
                            "2. Kadi moja ya biashara (Business Card) 1\n"
                            "3. Maudhui ya slaidi (Content Carousel) 1\n"
                            "Pakia (Upload) kazi zako zote hapa chini ili kukamilisha kozi na "
                            "kupata cheti chako."
                        ),
                        "required": True,
                        "graded": True,
                        "review_required": True,
                        "notify_tutor": True,
                        "pass_mark": Decimal("50.00"),
                        "max_attempts": 3,
                    },
                ],
            },
        ],
    },
    {
        "title": "Digital Marketing (Masoko Kidijitali) Kamili",
        "description": (
            "Kuwa na bidhaa nzuri haitoshi kama wateja hawakuoni. Karibu ujifunze mfumo kamili wa "
            "masoko kidijitali kuanzia misingi ya mitandao ya kijamii, uandaaji wa maudhui "
            "yanayouza, kuediti video kwa simu, matangazo ya kulipia (Ads), SEO, hadi kutumia "
            "Akili Mnemba (AI) kukuza biashara yako. Unaweza kusoma kozi nzima au kuchagua moduli "
            "moja unayohitaji zaidi kwa sasa."
        ),
        "tags": ["digital marketing", "masoko kidijitali", "social media", "seo", "ai", "biashara"],
        "structure": VersionStructure.MODULAR,
        "access_type": AccessType.PAID,
        "price_tzs": 35000,
        "units": [
            {
                "title": (
                    "Moduli ya 1: Utangulizi wa Masoko Kidijitali na Njia Zake "
                    "(Introduction & Channels)"
                ),
                "price_tzs": 5000,
                "youtube_url": "https://youtu.be/t4q3vwyqBc4?si=xd3edYyiSEh5EkHC",
                "transcript": (
                    "Utangulizi wa masoko kidijitali na njia kuu za kufikia wateja mtandaoni "
                    "Tanzania: mitandao ya kijamii, utafutaji (SEO), video, barua pepe, na "
                    "WhatsApp."
                ),
            },
            {
                "title": "Moduli ya 2: Masoko ya Mitandao ya Kijamii (Social Media Marketing)",
                "price_tzs": 5000,
                "youtube_url": "https://youtu.be/KHgSTJTbm90",
                "transcript": (
                    "Mikakati ya kukuza kurasa za Instagram, Facebook, na TikTok ili kujenga "
                    "uaminifu na kubadilisha wafuasi kuwa wateja."
                ),
            },
            {
                "title": "Moduli ya 3: Ubunifu wa Maudhui (Content Marketing)",
                "price_tzs": 5000,
                "text": (
                    "Katika moduli hii utajifunza jinsi ya kupanga kalenda ya maudhui, kuandika "
                    "ujumbe unaoshawishi wateja (copywriting), kusimulia hadithi ya bidhaa yako, "
                    "na kuandaa maudhui yanayojibu changamoto halisi za wateja wako."
                ),
            },
            {
                "title": (
                    "Moduli ya 4: Kuuza Kupitia Video na Kuedit Video Kwa Simu Yako "
                    "(Video Marketing)"
                ),
                "price_tzs": 5000,
                "youtube_url": "https://youtu.be/NomT2GXYNeA",
                "transcript": (
                    "Jinsi ya kurekodi na kuhariri (edit) video fupi za mauzo kwa kutumia simu "
                    "yako ya mkononi ili kuvutia wateja haraka."
                ),
            },
            {
                "title": "Moduli ya 5: Matangazo ya Kulipia (Paid Advertisement / PPC)",
                "price_tzs": 5000,
                "youtube_url": "https://youtu.be/PW31k3wF5ho?si=-iP41n9j_ezMKlpm",
                "transcript": (
                    "Misingi ya kuweka matangazo ya kulipia (Meta Ads / Google Ads), kulenga "
                    "wateja sahihi, kupanga bajeti, na kupima matokeo ya matangazo."
                ),
            },
            {
                "title": (
                    "Moduli ya 6: Kuonekana Kwenye Google na Utafutaji wa Mtandaoni Bila "
                    "Kulipia (SEO & Profile Optimization)"
                ),
                "price_tzs": 5000,
                "text": (
                    "Jifunze jinsi ya kuboresha Google Business Profile yako, kutumia maneno "
                    "muhimu (keywords) yanayotafutwa na wateja Tanzania, na kuonekana kwenye "
                    "Google Search na Google Maps bila kulipia matangazo."
                ),
            },
            {
                "title": "Moduli ya 7: Masoko ya Barua Pepe (Email Marketing)",
                "price_tzs": 5000,
                "text": (
                    "Jenga orodha ya wateja wako kupitia barua pepe, andika ujumbe unaofunguliwa "
                    "na kusomwa, na fuatilia wateja wa zamani ili warudi kununua tena."
                ),
            },
            {
                "title": "Moduli ya 8: Masoko ya WhatsApp Moja kwa Moja",
                "price_tzs": 5000,
                "text": (
                    "Tumia WhatsApp Business kitaalamu: weka katalogi ya bidhaa, majibu ya haraka "
                    "(Quick Replies), lebo za wateja (Labels), na mbinu za WhatsApp Status "
                    "zinazoleta maagizo ya kila siku."
                ),
            },
            {
                "title": (
                    "Moduli ya 9: Masoko ya Ushirikiano na Washawishi "
                    "(Influencer & Affiliate Marketing)"
                ),
                "price_tzs": 5000,
                "text": (
                    "Jinsi ya kuchagua washawishi (influencers) sahihi kwa bajeti yako, kupanga "
                    "makubaliano yenye tija, na kutumia mfumo wa washirika (affiliate) kuongeza "
                    "mauzo."
                ),
            },
            {
                "title": (
                    "Moduli ya 10: Matumizi ya Akili Mnemba Kwenye Masoko "
                    "(Integration of AI in Digital Marketing)"
                ),
                "price_tzs": 5000,
                "text": (
                    "Tumia zana za Akili Mnemba (AI) kuandaa mawazo ya maudhui, kuandika matangazo "
                    "ya Kiswahili, kuchambua soko, na kuokoa muda katika kuendesha kampeni za "
                    "masoko."
                ),
            },
        ],
    },
    {
        "title": "Kuweka Malengo na Mikakati ya Biashara",
        "description": (
            "Ondoka kwenye kuendesha biashara kwa kubahatisha; panga malengo ya mauzo na "
            "usimamizi wa fedha."
        ),
        "tags": ["malengo", "mikakati", "biashara", "mauzo", "fedha"],
        "structure": VersionStructure.STANDALONE,
        "access_type": AccessType.FREE,
        "price_tzs": 0,
        "units": [
            {
                "title": "Kuweka Malengo na Mikakati ya Biashara",
                "price_tzs": None,
                "youtube_url": "https://youtu.be/lWEtvYCSOrY",
                "transcript": (
                    "Somo la kuweka malengo mahsusi ya biashara (SMART goals), kupanga malengo ya "
                    "mauzo ya mwezi, na kusimamia mtiririko wa fedha ili biashara ikue."
                ),
            }
        ],
    },
    {
        "title": "Kutambua Fursa za Biashara na Wazo Bora la Biashara",
        "description": (
            "Jifunze jinsi ya kutambua fursa halisi za biashara sokoni na kuchagua wazo bora la "
            "biashara lenye tija kwa wajasiriamali wa Tanzania."
        ),
        "tags": ["fursa za biashara", "wazo la biashara", "ujasiriamali", "biashara"],
        "structure": VersionStructure.STANDALONE,
        "access_type": AccessType.FREE,
        "price_tzs": 0,
        "units": [
            {
                "title": "Kutambua Fursa za Biashara na Wazo Bora la Biashara",
                "price_tzs": None,
                "youtube_url": "https://youtu.be/fdwBihFNuF8",
                "transcript": (
                    "Jinsi ya kutambua changamoto za jamii zinazoweza kuwa fursa za biashara na "
                    "kuchuja wazo bora la biashara kabla ya kuwekeza mtaji."
                ),
            }
        ],
    },
]


def _get_or_create_curator(session: Session) -> User:
    admin = (
        session.execute(
            select(User).where(User.role == UserRole.SUPER_ADMIN).order_by(User.created_at.asc())
        )
        .scalars()
        .first()
    )
    if admin is not None:
        return admin
    curator = User(
        name="Kua Kidijitali Admin",
        email="admin@kuakidijitali.co.tz",
        password_hash=None,
        role=UserRole.SUPER_ADMIN,
        active=True,
        interests=[],
    )
    session.add(curator)
    session.flush()
    return curator


def seed_courses() -> None:
    settings = get_settings()
    engine = create_engine(settings.database_url, **engine_kwargs_for(settings.database_url))
    now = utc_now()

    with Session(engine) as session:
        curator = _get_or_create_curator(session)
        created_count = 0
        skipped_count = 0

        for spec in COURSES_DATA:
            existing = (
                session.execute(select(CourseVersion).where(CourseVersion.title == spec["title"]))
                .scalars()
                .first()
            )
            if existing is not None:
                skipped_count += 1
                print(f"SKIP (exists): {spec['title']}")
                continue

            course = Course(created_by=curator.id)
            session.add(course)
            session.flush()

            version = CourseVersion(
                course_id=course.id,
                version_number=1,
                title=spec["title"],
                description=spec["description"],
                tags=spec["tags"],
                structure=spec["structure"],
                access_type=spec["access_type"],
                price_tzs=spec["price_tzs"],
                status=VersionStatus.PUBLISHED,
                published_at=now,
            )
            session.add(version)
            session.flush()

            for pos, unit_spec in enumerate(spec["units"], start=1):
                unit = Unit(
                    version_id=version.id,
                    title=unit_spec["title"],
                    position=pos,
                    required=True,
                    price_tzs=unit_spec.get("price_tzs"),
                )
                session.add(unit)
                session.flush()

                if unit_spec.get("youtube_url"):
                    session.add(
                        Resource(
                            unit_id=unit.id,
                            type=ResourceType.YOUTUBE,
                            title=unit_spec["title"],
                            url=unit_spec["youtube_url"],
                            transcript=unit_spec.get("transcript"),
                        )
                    )
                elif unit_spec.get("text"):
                    session.add(
                        Resource(
                            unit_id=unit.id,
                            type=ResourceType.TEXT,
                            title=unit_spec["title"],
                            text=unit_spec["text"],
                        )
                    )

                for assess_spec in unit_spec.get("assessments", []):
                    assessment = Assessment(unit_id=unit.id)
                    session.add(assessment)
                    session.flush()
                    rev = AssessmentRevision(
                        assessment_id=assessment.id,
                        number=1,
                        type=assess_spec["type"],
                        title=assess_spec["title"],
                        instructions=assess_spec.get("instructions"),
                        required=assess_spec.get("required", True),
                        graded=assess_spec.get("graded", True),
                        review_required=assess_spec.get("review_required", False),
                        notify_tutor=assess_spec.get("notify_tutor", False),
                        pass_mark=assess_spec.get("pass_mark"),
                        max_attempts=assess_spec.get("max_attempts"),
                        created_by=curator.id,
                    )
                    session.add(rev)
                    session.flush()
                    for q_pos, q_spec in enumerate(assess_spec.get("questions", []), start=1):
                        question = Question(
                            revision_id=rev.id,
                            text=q_spec["text"],
                            position=q_pos,
                            points=q_spec["points"],
                        )
                        session.add(question)
                        session.flush()
                        for o_pos, (opt_text, is_correct) in enumerate(q_spec["options"], start=1):
                            session.add(
                                Option(
                                    question_id=question.id,
                                    text=opt_text,
                                    position=o_pos,
                                    correct=is_correct,
                                )
                            )

            created_count += 1
            print(
                f"CREATED: {spec['title']} ({len(spec['units'])} unit(s), {spec['price_tzs']} TZS)"
            )

        session.commit()
        print(f"Done: {created_count} created, {skipped_count} already present.")
    engine.dispose()


if __name__ == "__main__":
    seed_courses()
