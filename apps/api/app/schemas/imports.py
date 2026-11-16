from typing import Literal
from pydantic import BaseModel, Field, field_validator

DATA_CLASSIFICATION = "anonymised_or_synthetic_only"
ImportDataType = Literal["orders", "shipment_events", "customer_messages", "refund_requests"]


class ImportBatchCreate(BaseModel):
    data_type: ImportDataType
    filename: str = Field(min_length=1, max_length=512)
    csv_content: str = Field(min_length=1, max_length=1_000_000)
    idempotency_key: str | None = Field(default=None, max_length=255)
    data_classification: Literal["anonymised_or_synthetic_only"]


class ImportSummary(BaseModel):
    total_rows: int
    valid_rows: int
    warning_rows: int
    rejected_rows: int
    duplicate_rows: int
    unmatched_rows: int


class ImportBatchOut(BaseModel):
    batch_id: str
    status: str
    data_type: str
    sha256: str
    idempotent_reuse: bool
    summary: ImportSummary


class ImportPreviewOut(ImportBatchOut):
    column_mapping: dict[str, str]
    sample_rows: list[dict]
    unrecognized_columns: list[str]


class ImportAuditOut(BaseModel):
    id: int
    action: str
    payload_json: dict
    created_at: str


class ImportRowOut(BaseModel):
    source_row_number: int
    row_status: str
    errors: list[dict]
    warnings: list[dict]
    normalized_row: dict | None


class ImportBatchDetailOut(BaseModel):
    batch_id: str
    status: str
    data_type: str
    filename: str
    sha256: str
    data_classification: str
    summary: ImportSummary

