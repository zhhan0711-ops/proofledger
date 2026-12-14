"""Migration-level assertions; run with RUN_POSTGRES_INTEGRATION=true."""

import pytest
from sqlalchemy import inspect

from app.database import engine

pytestmark = pytest.mark.postgres_integration


def test_returns_eligibility_tables_and_guardrail_constraints_are_migrated():
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert {"order_items", "return_exchange_requests", "return_policies", "inventory_snapshots", "policy_decision_records"}.issubset(tables)
    constraints = {item["name"] for item in inspector.get_check_constraints("policy_decision_records")}
    assert {"ck_policy_decision_records_decision", "ck_policy_decision_records_selection_basis", "ck_policy_decision_records_confirmation"}.issubset(constraints)
