from .issues import router as issues_router
from .metrics import router as metrics_router
from .projects import router as projects_router
from .refresh import router as refresh_router
from .shared import router as shared_router

__all__ = [
    "ai_router",
    "issues_router",
    "metrics_router",
    "projects_router",
    "refresh_router",
    "shared_router",
]
from .ai import router as ai_router
