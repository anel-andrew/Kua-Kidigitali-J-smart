"""Settle pending Snippe payments by polling their checkout sessions (BE-09 reconciliation).

Run periodically (for example every 10 minutes) until a job runner is chosen (MEMORY D9):
    python scripts/reconcile_payments.py
Uses DATABASE_URL and SNIPPE_* from the environment. Prints counts only, no payment data.
"""

from __future__ import annotations

import asyncio
import sys

from app.core.config import get_settings
from app.database.session import get_session_factory
from app.integrations.snippe.client import SnippeClient
from app.modules.payments.service import PaymentService


async def main() -> None:
    settings = get_settings()
    async with get_session_factory()() as session:
        counts = await PaymentService(session, settings, SnippeClient(settings)).reconcile_pending()
        await session.commit()
    print(counts)


if __name__ == "__main__":
    if sys.platform == "win32":
        # psycopg async cannot use the Windows ProactorEventLoop.
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())  # type: ignore[attr-defined]
    asyncio.run(main())
