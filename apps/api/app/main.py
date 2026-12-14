from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .api.cases import router as cases_router
from .api.imports import router as imports_router
from .api.candidates import candidates_router, links_router, queue_router
from .api.eligibility import router as eligibility_router
from .database import Base, SessionLocal, engine
from .seed.data import seed_database

def create_app(settings: dict | None = None) -> FastAPI:
    """Create an app with a bounded, idempotent lifespan and no background tasks."""
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # PostgreSQL schema ownership belongs exclusively to Alembic. SQLite is
        # used only by the isolated test configuration and remains self-contained.
        if engine.dialect.name == "sqlite":
            Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            seed_database(db)
        yield

    application = FastAPI(title="ProofLedger API", version="0.1.0", description="Sandbox-only dispute evidence workspace", lifespan=lifespan)
    application.state.settings = settings or {"testing": False}
    application.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
    application.include_router(cases_router)
    application.include_router(imports_router)
    application.include_router(candidates_router)
    application.include_router(links_router)
    application.include_router(queue_router)
    application.include_router(eligibility_router)

    @application.get("/health")
    def health():
        return {"status": "ok", "mode": "sandbox"}
    return application

app = create_app()

