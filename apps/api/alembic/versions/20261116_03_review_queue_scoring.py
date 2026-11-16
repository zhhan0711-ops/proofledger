"""Phase D review queue, deterministic score history and explicit case start."""
from alembic import op
import sqlalchemy as sa

revision="20261116_03"
down_revision="20261115_02"
branch_labels=None
depends_on=None

def upgrade():
    # The original sandbox Order model predated the import model.  Bring it
    # under the same no-float monetary rule before imported candidates create
    # Cases from it.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    op.execute("ALTER TABLE orders ALTER COLUMN amount TYPE NUMERIC(18, 4) USING amount::numeric")

    # The Phase A baseline uses current ORM metadata for fresh databases.  It
    # can therefore already contain these current Case columns, while an
    # upgraded legacy database does not.  Add only columns that are absent.
    case_columns = {column["name"] for column in inspector.get_columns("cases")}
    if "candidate_id" not in case_columns:
        op.add_column("cases", sa.Column("candidate_id", sa.String(64), nullable=True))
    if "imported_data_snapshot_json" not in case_columns:
        op.add_column("cases", sa.Column("imported_data_snapshot_json", sa.JSON(), nullable=True))

    candidate_unique_exists = any(
        constraint.get("column_names") == ["candidate_id"]
        for constraint in inspector.get_unique_constraints("cases")
    ) or any(
        index.get("unique") and index.get("column_names") == ["candidate_id"]
        for index in inspector.get_indexes("cases")
    )
    if not candidate_unique_exists:
        op.create_unique_constraint("uq_cases_candidate_id", "cases", ["candidate_id"])

    if "candidate_scores" not in inspector.get_table_names():
        op.create_table("candidate_scores",sa.Column("id",sa.String(64),primary_key=True),sa.Column("candidate_id",sa.String(64),sa.ForeignKey("case_candidates.id"),nullable=False),sa.Column("score",sa.Integer(),nullable=False),sa.Column("score_version",sa.Integer(),nullable=False),sa.Column("input_hash",sa.String(64),nullable=False),sa.Column("breakdown_json",sa.JSON(),nullable=False),sa.Column("missing_components_json",sa.JSON(),nullable=False),sa.Column("linked_records_json",sa.JSON(),nullable=False),sa.Column("created_at",sa.DateTime(),nullable=False),sa.CheckConstraint("score >= 0 AND score <= 100",name="ck_candidate_scores_range"),sa.CheckConstraint("score_version >= 1",name="ck_candidate_scores_version"))
        op.create_index("uq_candidate_scores_version","candidate_scores",["candidate_id","score_version"],unique=True)
        op.create_index("ix_candidate_scores_candidate_id","candidate_scores",["candidate_id"])

def downgrade():
    op.drop_table("candidate_scores")
    op.drop_constraint("uq_cases_candidate_id","cases",type_="unique")
    op.drop_column("cases","imported_data_snapshot_json")
    op.drop_column("cases","candidate_id")
    op.execute("ALTER TABLE orders ALTER COLUMN amount TYPE DOUBLE PRECISION USING amount::double precision")
