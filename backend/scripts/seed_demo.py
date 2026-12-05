# ruff: noqa: E501  (lesson text reads better unwrapped)
"""Seed synthetic demo data for local development (ROADMAP pilot: 3 courses, 5 learners).

    python scripts/seed_demo.py            # API must be running on http://localhost:8000

Creates a demo admin, a tutor, five learners and three published courses through the public
API, so every rule the API enforces also applies to the seed. All people and content are
invented. Refuses to run unless ENVIRONMENT=local. Safe to re-run: existing data is skipped.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select

from app.core.config import get_settings
from app.core.permissions import UserRole
from app.core.security import hash_password
from app.database import models as _models  # noqa: F401  (registers every model)
from app.database.session import get_session_factory
from app.modules.auth.models import User

API = os.environ.get("KK_API_URL", "http://localhost:8000/api/v1")
PASSWORD_FILE = Path(__file__).parent / ".demo-password"


def demo_password() -> str:
    """The demo accounts' password: KK_DEMO_PASSWORD, else one generated once and kept in a
    file that is not in git. No password is written in this repository."""
    if value := os.environ.get("KK_DEMO_PASSWORD"):
        return value
    if not PASSWORD_FILE.exists():
        PASSWORD_FILE.write_text(secrets.token_urlsafe(12) + "\n", encoding="utf-8")
        PASSWORD_FILE.chmod(0o600)
    return PASSWORD_FILE.read_text(encoding="utf-8").strip()


def ensure_local() -> None:
    """Refuse to run unless the app, its database and the API are all on this machine.

    ENVIRONMENT defaults to "local", so it cannot be the only guard: a shell pointed at a
    staging database with ENVIRONMENT unset would otherwise get a demo super admin.
    """
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    settings = get_settings()
    if settings.environment != "local":
        sys.exit("Demo data is only for ENVIRONMENT=local.")
    for label, url in (("DATABASE_URL", settings.database_url), ("KK_API_URL", API)):
        if urlsplit(url.replace("+psycopg", "")).hostname not in local_hosts:
            sys.exit(f"{label} does not point at this machine; refusing to seed demo data.")


PASSWORD = demo_password()
ADMIN = ("Msimamizi wa Demo", "admin@demo.example.com")
TUTOR = ("Neema Mwakyusa", "neema@demo.example.com")
LEARNERS = [
    ("Juma Hamisi", "juma@demo.example.com"),
    ("Rehema Salum", "rehema@demo.example.com"),
    ("Baraka Mollel", "baraka@demo.example.com"),
    ("Zawadi Kimaro", "zawadi@demo.example.com"),
    ("Amina Rashidi", "amina@demo.example.com"),
]

COURSES = [
    {
        "title": "Uza kwa WhatsApp Business",
        "description": "Fungua duka lako kwenye WhatsApp: katalogi ya bidhaa, majibu ya haraka, "
        "na jinsi ya kumfuatilia mteja hadi anunue.",
        "access_type": "free",
        "price_tzs": 0,
        "structure": "modular",
        "tags": ["whatsapp", "mauzo", "wanaoanza"],
        "units": [
            {
                "title": "Fungua akaunti ya biashara",
                "lessons": [
                    (
                        "WhatsApp Business ni nini?",
                        "WhatsApp Business ni programu ya bure iliyotengenezwa kwa wafanyabiashara. "
                        "Inafanana na WhatsApp ya kawaida, lakini inakuongezea wasifu wa biashara, "
                        "katalogi ya bidhaa na majibu ya haraka.\n\n"
                        "Tofauti kuu ni tatu:\n"
                        "1. Wasifu wa biashara unaonyesha saa za kazi, mahali ulipo na maelezo ya huduma.\n"
                        "2. Katalogi inamwonyesha mteja bidhaa zako na bei bila kukuuliza.\n"
                        "3. Majibu ya haraka yanakuokolea muda kwa maswali yanayojirudia.\n\n"
                        "Unaweza kutumia namba yako ya sasa au namba mpya ya biashara. Tunapendekeza "
                        "namba ya biashara ili maisha binafsi na kazi visichanganyike.",
                    ),
                    (
                        "Jaza wasifu wa biashara",
                        "Fungua Mipangilio, kisha Zana za biashara, kisha Wasifu wa biashara.\n\n"
                        "Jaza mambo haya:\n"
                        "- Jina la biashara kama wateja wanavyolijua.\n"
                        "- Picha ya wasifu: nembo yako au picha safi ya bidhaa kuu.\n"
                        "- Maelezo mafupi: unauza nini na unamhudumia nani.\n"
                        "- Saa za kazi, ili mteja ajue lini atajibiwa.\n"
                        "- Mahali ulipo, kama una duka la kutembelewa.\n\n"
                        "Wasifu uliojaa unamfanya mteja mpya akuamini kabla hata hajakuandikia.",
                    ),
                ],
                "mcq": {
                    "title": "Jaribio: misingi ya WhatsApp Business",
                    "pass_mark": 50,
                    "max_attempts": 3,
                    "questions": [
                        (
                            "Ni kipi kati ya hivi kinapatikana kwenye WhatsApp Business pekee?",
                            [
                                ("Katalogi ya bidhaa", True),
                                ("Kutuma picha", False),
                                ("Simu za sauti", False),
                            ],
                        ),
                        (
                            "Chagua mambo yote yanayofaa kuwekwa kwenye wasifu wa biashara.",
                            [
                                ("Saa za kazi", True),
                                ("Maelezo ya unachouza", True),
                                ("Nenosiri la simu yako", False),
                            ],
                        ),
                    ],
                },
            },
            {
                "title": "Tengeneza katalogi ya bidhaa",
                "lessons": [
                    (
                        "Piga picha inayouza",
                        "Picha ndiyo muuzaji wako wa kwanza. Huhitaji kamera ya gharama; simu inatosha "
                        "ukifuata kanuni hizi:\n\n"
                        "- Tumia mwanga wa mchana karibu na dirisha au mlango.\n"
                        "- Weka bidhaa kwenye mandhari safi ya rangi moja.\n"
                        "- Piga picha tatu: mbele, pembeni, na bidhaa ikitumika.\n"
                        "- Futa lenzi ya simu kabla ya kupiga.\n\n"
                        "Epuka kuandika maandishi mengi juu ya picha. Bei na maelezo vina sehemu yake "
                        "kwenye katalogi.",
                    ),
                    (
                        "Ongeza bidhaa na bei",
                        "Fungua Zana za biashara, kisha Katalogi, kisha Ongeza bidhaa.\n\n"
                        "Kwa kila bidhaa andika:\n"
                        "- Jina linaloeleweka, mfano: Kitenge cha pamba, mita 6.\n"
                        "- Bei kamili kwa shilingi. Mteja anayeona bei haulizi mara mbili.\n"
                        "- Maelezo: ukubwa, rangi zilizopo, na muda wa kufikisha.\n\n"
                        "Anza na bidhaa tano zinazouzika zaidi. Katalogi fupi iliyokamilika ni bora "
                        "kuliko ndefu isiyo na bei.",
                    ),
                ],
                "practical": {
                    "title": "Kazi: katalogi ya bidhaa zako tatu",
                    "instructions": "Ongeza bidhaa tatu kwenye katalogi yako ya WhatsApp Business, "
                    "kila moja na picha, bei na maelezo. Piga picha ya skrini ya katalogi "
                    "uiwasilishe hapa, au weka kiungo cha katalogi yako.",
                },
            },
            {
                "title": "Jibu wateja haraka",
                "lessons": [
                    (
                        "Majibu ya haraka na ujumbe wa kukaribisha",
                        "Wateja wengi huuliza maswali yale yale: bei, mahali, na jinsi ya kulipa. "
                        "Majibu ya haraka yanakuwezesha kujibu kwa kuandika alama ya / na neno fupi.\n\n"
                        "Tengeneza haya matatu kwanza:\n"
                        "- /bei: orodha ya bei au kiungo cha katalogi.\n"
                        "- /lipa: namba ya kulipia na jina linaloonekana.\n"
                        "- /fika: maelekezo ya kufika dukani au gharama za usafirishaji.\n\n"
                        "Kisha washa ujumbe wa kukaribisha ili mteja mpya apate jibu hata ukiwa na "
                        "shughuli nyingine. Mteja anayejibiwa ndani ya dakika tano ana uwezekano "
                        "mkubwa zaidi wa kununua.",
                    ),
                ],
                "exercise": {
                    "title": "Zoezi: andika majibu yako matatu ya haraka",
                    "instructions": "Tengeneza majibu ya haraka ya /bei, /lipa na /fika kwenye "
                    "simu yako, kisha jitumie ujumbe kuyajaribu.",
                },
            },
        ],
    },
    {
        "title": "Pokea malipo kwa simu bila hasara",
        "description": "Lipa Namba, kumbukumbu za kila siku, na jinsi ya kujikinga na "
        "matapeli wa miamala.",
        "access_type": "free",
        "price_tzs": 0,
        "structure": "standalone",
        "tags": ["malipo", "fedha", "wanaoanza"],
        "units": [
            {
                "title": "Malipo ya simu kwa biashara",
                "lessons": [
                    (
                        "Kwa nini utumie Lipa Namba",
                        "Lipa Namba ni namba ya biashara ya kupokea malipo. Mteja halipi ada ya kutuma, "
                        "na wewe unapata kumbukumbu ya kila muamala.\n\n"
                        "Faida zake:\n"
                        "- Fedha za biashara hazichanganyiki na zako binafsi.\n"
                        "- Jina la biashara linaonekana kwa mteja, hivyo anaamini analipa mahali sahihi.\n"
                        "- Taarifa ya miamala inakusaidia kuomba mkopo baadaye.\n\n"
                        "Bandika namba yako mahali panapoonekana dukani na uiweke kwenye wasifu wako "
                        "wa mtandaoni.",
                    ),
                    (
                        "Jikinge na matapeli",
                        "Matapeli hutegemea haraka yako. Kanuni tatu zinakulinda:\n\n"
                        "1. Thibitisha kwenye salio lako, si kwenye ujumbe. Ujumbe wa kughushi "
                        "unafanana kabisa na wa kweli.\n"
                        "2. Usirudishe fedha kwa mtu anayesema ametuma kwa makosa kabla hujaona salio "
                        "limeongezeka.\n"
                        "3. Usimpe mtu yeyote namba yako ya siri, hata akijitambulisha kama mhudumu.\n\n"
                        "Ukiwa na shaka, mwambie mteja asubiri dakika moja ukague salio. Mteja halali "
                        "hatakasirika.",
                    ),
                ],
                "mcq": {
                    "title": "Jaribio: usalama wa malipo",
                    "pass_mark": 60,
                    "max_attempts": None,
                    "questions": [
                        (
                            "Mteja anakuonyesha ujumbe wa malipo kwenye simu yake. Unafanya nini kwanza?",
                            [
                                ("Unakagua salio lako mwenyewe", True),
                                ("Unampa bidhaa mara moja", False),
                                ("Unamwomba akutumie picha ya ujumbe", False),
                            ],
                        ),
                    ],
                },
            },
        ],
    },
    {
        "title": "Matangazo ya Instagram yanayoleta wateja",
        "description": "Kutoka picha hadi tangazo la kulipia: panga maudhui ya wiki, andika maelezo "
        "yanayouza, na upime matokeo ya kila shilingi.",
        "access_type": "paid",
        "price_tzs": 15000,
        "structure": "modular",
        "tags": ["instagram", "matangazo", "mauzo"],
        "units": [
            {
                "title": "Wasifu unaomshawishi mgeni",
                "lessons": [
                    (
                        "Sekunde tatu za kwanza",
                        "Mgeni anaamua ndani ya sekunde tatu kama atakufuata. Wasifu wako ujibu maswali "
                        "matatu: unauza nini, uko wapi, na ananunuaje.\n\n"
                        "Mfano mzuri: Viatu vya ngozi vya mikono. Arusha. Agiza kwa WhatsApp, "
                        "tunafikisha nchi nzima.\n\n"
                        "Weka kiungo kimoja tu, cha WhatsApp Business yako.",
                    ),
                ],
            },
            {
                "title": "Maudhui ya wiki nzima",
                "lessons": [
                    (
                        "Mpango wa machapisho matano",
                        "Usichapishe bidhaa pekee. Changanya aina tano kwa wiki:\n\n"
                        "- Jumatatu: bidhaa mpya.\n"
                        "- Jumanne: mteja aliyeridhika.\n"
                        "- Jumatano: nyuma ya pazia, unavyotengeneza au kufungasha.\n"
                        "- Alhamisi: somo fupi linalomsaidia mteja.\n"
                        "- Ijumaa: ofa ya mwisho wa wiki.\n\n"
                        "Andaa picha zote Jumapili ili wiki nzima uwe na muda wa kuhudumia wateja.",
                    ),
                ],
                "practical": {
                    "title": "Kazi: tangazo lako la kwanza",
                    "instructions": "Tengeneza tangazo moja la bidhaa yako kwa kutumia Canva au simu "
                    "yako. Wasilisha picha ya tangazo pamoja na maelezo utakayoyaandika chini yake.",
                },
            },
            {
                "title": "Tangazo la kulipia",
                "lessons": [
                    (
                        "Anza na bajeti ndogo",
                        "Tangazo la kwanza ni la kujifunza, si la kutajirika. Anza na TSh 5,000 kwa siku "
                        "tatu.\n\n"
                        "Chagua chapisho ambalo tayari limependwa zaidi, lenga mkoa wako pekee, na "
                        "uelekeze watu WhatsApp. Baada ya siku tatu gawanya gharama kwa idadi ya "
                        "wateja waliokuandikia. Hiyo ndiyo gharama yako ya kupata mteja mmoja.",
                    ),
                ],
            },
        ],
    },
]


async def ensure_user(name: str, email: str, role: UserRole) -> None:
    async with get_session_factory()() as session:
        if await session.scalar(select(User.id).where(User.email == email)):
            return
        session.add(
            User(
                name=name,
                email=email,
                password_hash=hash_password(PASSWORD),
                role=role,
                active=True,
                interests=[],
            )
        )
        await session.commit()


class Client:
    def __init__(self, http: httpx.AsyncClient, token: str) -> None:
        self.http = http
        self.headers = {"Authorization": f"Bearer {token}"}

    async def call(self, method: str, path: str, ok: tuple[int, ...] = (200, 201), **kwargs):
        headers = {**self.headers, **kwargs.pop("headers", {})}
        response = await self.http.request(method, API + path, headers=headers, **kwargs)
        if response.status_code not in ok:
            sys.exit(f"{method} {path} -> {response.status_code}: {response.text}")
        return response.json() if response.content else None


async def login(http: httpx.AsyncClient, email: str) -> Client:
    response = await http.post(API + "/auth/login", json={"email": email, "password": PASSWORD})
    if response.status_code != 200:
        sys.exit(f"Login failed for {email}: {response.status_code} {response.text}")
    return Client(http, response.json()["access_token"])


async def build_course(tutor: Client, course: dict) -> dict:
    fields = ("title", "description", "access_type", "price_tzs", "structure", "tags")
    version = await tutor.call("POST", "/courses", json={k: course[k] for k in fields})
    built = {"version": version, "units": []}
    for unit_spec in course["units"]:
        unit = await tutor.call(
            "POST", f"/versions/{version['id']}/units", json={"title": unit_spec["title"]}
        )
        for title, text in unit_spec["lessons"]:
            await tutor.call(
                "POST",
                f"/units/{unit['id']}/resources",
                json={"type": "text", "title": title, "text": text},
            )
        entry = {"unit": unit, "mcq": None}
        if mcq := unit_spec.get("mcq"):
            entry["mcq"] = await tutor.call(
                "POST",
                f"/units/{unit['id']}/assessments",
                json={
                    "type": "mcq",
                    "title": mcq["title"],
                    "required": True,
                    "pass_mark": mcq["pass_mark"],
                    "max_attempts": mcq["max_attempts"],
                    "questions": [
                        {
                            "text": text,
                            "points": 1,
                            "options": [{"text": o, "correct": c} for o, c in options],
                        }
                        for text, options in mcq["questions"]
                    ],
                },
            )
        if practical := unit_spec.get("practical"):
            await tutor.call(
                "POST",
                f"/units/{unit['id']}/assessments",
                json={
                    "type": "practical",
                    "title": practical["title"],
                    "instructions": practical["instructions"],
                    "required": False,
                    "graded": True,
                    "review_required": True,
                    "notify_tutor": True,
                },
            )
        if exercise := unit_spec.get("exercise"):
            await tutor.call(
                "POST",
                f"/units/{unit['id']}/assessments",
                json={
                    "type": "exercise",
                    "title": exercise["title"],
                    "instructions": exercise["instructions"],
                    "required": False,
                },
            )
        built["units"].append(entry)
    await tutor.call("POST", f"/versions/{version['id']}/publish")
    return built


async def learn(learner: Client, built: dict, units_to_finish: int, correct: bool) -> None:
    """Enrol, then work through the first units like a learner would."""
    version_id = built["version"]["id"]
    await learner.call("POST", f"/versions/{version_id}/enroll")
    for entry in built["units"][:units_to_finish]:
        if entry["mcq"]:
            view = await learner.call("GET", f"/assessments/{entry['mcq']['id']}")
            staff = {q["text"]: q for q in entry["mcq"]["questions"]}
            answers = []
            for question in view["questions"]:
                key = staff[question["text"]]
                right = set(key["correct_option_ids"])
                by_text = {o["id"]: o["text"] for o in key["options"]}
                right_texts = {by_text[i] for i in right}
                chosen = [o["id"] for o in question["options"] if o["text"] in right_texts]
                if not correct:
                    chosen = [o["id"] for o in question["options"] if o["id"] not in chosen][:1]
                answers.append({"question_id": question["id"], "option_ids": chosen})
            await learner.call(
                "POST",
                f"/assessments/{entry['mcq']['id']}/submissions",
                headers={"Idempotency-Key": str(uuid.uuid4())},
                json={"revision_id": view["revision_id"], "answers": answers},
            )
        if correct:
            await learner.call("POST", f"/units/{entry['unit']['id']}/complete")


async def main() -> None:
    ensure_local()
    await ensure_user(*ADMIN, UserRole.SUPER_ADMIN)

    async with httpx.AsyncClient(timeout=30) as http:
        admin = await login(http, ADMIN[1])
        existing = await admin.call("GET", "/staff/courses")
        if existing["total"]:
            sys.exit("Courses already exist; nothing seeded. Demo accounts are unchanged.")

        await admin.call(
            "POST",
            "/users",
            ok=(201, 409),
            json={"name": TUTOR[0], "email": TUTOR[1], "role": "tutor", "password": PASSWORD},
        )
        tutor = await login(http, TUTOR[1])
        built = [await build_course(tutor, course) for course in COURSES]

        # (free course units finished, answers correct, also takes the payments course)
        plans = [
            (3, True, True),
            (1, True, True),
            (1, False, False),
            (2, True, False),
            (0, True, True),
        ]
        for (name, email), (finished, correct, second) in zip(LEARNERS, plans, strict=True):
            await http.post(
                API + "/auth/register", json={"name": name, "email": email, "password": PASSWORD}
            )
            learner = await login(http, email)
            await learner.call("PATCH", "/me", json={"interests": ["mauzo", "instagram"]})
            await learn(learner, built[0], finished, correct)
            if second:
                await learn(learner, built[1], 1 if finished else 0, True)

    print("Demo data created. Every account uses the password:", PASSWORD)
    for label, (_, email) in [("admin", ADMIN), ("tutor", TUTOR), ("learner", LEARNERS[0])]:
        print(f"  {label:8} {email}")


if __name__ == "__main__":
    asyncio.run(main())
