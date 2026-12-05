"""Import every ORM model so `Base.metadata` is complete (Alembic, tests, create_all)."""

from __future__ import annotations

from app.modules.ai import models as ai_models
from app.modules.assessments import models as assessment_models
from app.modules.auth import models as auth_models
from app.modules.certificates import models as certificate_models
from app.modules.content import models as content_models
from app.modules.courses import models as course_models
from app.modules.files import models as file_models
from app.modules.grading import models as grading_models
from app.modules.notifications import models as notification_models
from app.modules.payments import models as payment_models
from app.modules.progress import models as progress_models
from app.modules.submissions import models as submission_models
from app.modules.team import models as team_models

__all__ = [
    "ai_models",
    "assessment_models",
    "auth_models",
    "certificate_models",
    "content_models",
    "course_models",
    "file_models",
    "grading_models",
    "notification_models",
    "payment_models",
    "progress_models",
    "submission_models",
    "team_models",
]
