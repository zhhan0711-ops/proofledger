from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from .api.cases import router as cases_router
from .database import Base, SessionLocal, engine
from .seed.data import seed_database

def create_app(settings: dict | None = None) -> FastAPI:
    """Create an app with a bounded, idempotent lifespan and no background tasks."""
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        Base.metadata.create_all(bind=engine)
        # Lightweight development migration for existing Docker volumes created
        # before Manual Sandbox Case Creation. Production should use Alembic.
        columns = {column["name"] for column in inspect(engine).get_columns("cases")}
        if "data_origin" not in columns:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE cases ADD COLUMN data_origin VARCHAR(40) NOT NULL DEFAULT 'sample_sandbox'"))
        with SessionLocal() as db:
            seed_database(db)
        yield

    application = FastAPI(title="ProofLedger API", version="0.1.0", description="Sandbox-only dispute evidence workspace", lifespan=lifespan)
    application.state.settings = settings or {"testing": False}
    application.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
    application.include_router(cases_router)

    @application.get("/health")
    def health():
        return {"status": "ok", "mode": "sandbox"}
    return application

app = create_app()

