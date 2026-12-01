"""Import every ORM model so `Base.metadata` is complete (Alembic, tests, create_all)."""

from __future__ import annotations

from app.modules.auth import models as auth_models
from app.modules.content import models as content_models
from app.modules.courses import models as course_models
from app.modules.files import models as file_models
from app.modules.progress import models as progress_models

__all__ = ["auth_models", "content_models", "course_models", "file_models", "progress_models"]
