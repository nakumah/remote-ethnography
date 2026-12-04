from contextlib import asynccontextmanager

from fastapi import FastAPI

from .auth import router as auth_router
from .backups import router as backups_router
from .database import initialize_database
from .conversation_deletion import initialize_deletion_schema, router as conversation_deletion_router
from .exports import router as exports_router
from .imports import router as imports_router
from .media import initialize_media_tables, router as media_router
from .participants import router as participants_router
from .participant_deletion import router as participant_deletion_router
from .research import initialize_research_tables, router as research_router
from .search import router as search_router
from .workflows import initialize_conversation_link_schema, initialize_workflow_tables, router as workflows_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize the database schemas before the application serves requests."""
    initialize_database()
    initialize_research_tables()
    initialize_workflow_tables()
    initialize_media_tables()
    initialize_deletion_schema()
    initialize_conversation_link_schema()
    yield


app = FastAPI(title="Remote Ethnography Research Workspace", lifespan=lifespan)
app.include_router(auth_router, prefix="/api/auth", tags=["authentication"])
app.include_router(backups_router, prefix="/api/backups", tags=["backups"])
app.include_router(imports_router, prefix="/api/imports", tags=["imports"])
app.include_router(media_router, prefix="/api/participants", tags=["media"])
app.include_router(conversation_deletion_router, prefix="/api/participants", tags=["participants"])
app.include_router(research_router, prefix="/api", tags=["research"])
app.include_router(search_router, prefix="/api", tags=["search"])
app.include_router(workflows_router, prefix="/api", tags=["workflows"])
app.include_router(exports_router, prefix="/api", tags=["exports"])
app.include_router(
    participants_router, prefix="/api/participants", tags=["participants"]
)
app.include_router(
    participant_deletion_router, prefix="/api/participants", tags=["participants"]
)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report that the API process is responding."""
    return {"status": "ok"}
