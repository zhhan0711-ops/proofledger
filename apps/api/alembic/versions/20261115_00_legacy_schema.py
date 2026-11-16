"""Baseline legacy ProofLedger schema for fresh PostgreSQL databases.

This bootstrap is deliberately idempotent so existing pre-Alembic Docker
volumes can be stamped without recreating their pre-existing core tables.
"""
from alembic import op
from app.database import Base
from app.models.core import AgentAnalysis, AuditLog, Case, CaseBrief, CaseReview, Evidence, EvidenceEvent, Order

revision = "20261115_00"
down_revision = None
branch_labels = None
depends_on = None

LEGACY_TABLES = [
    Case.__table__, Order.__table__, Evidence.__table__, EvidenceEvent.__table__,
    AuditLog.__table__, AgentAnalysis.__table__, CaseReview.__table__, CaseBrief.__table__,
]

def upgrade():
    Base.metadata.create_all(bind=op.get_bind(), tables=LEGACY_TABLES, checkfirst=True)

def downgrade():
    # A baseline must never destroy pre-Alembic case data.
    pass
