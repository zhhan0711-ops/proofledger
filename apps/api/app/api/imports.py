import csv
import io
import json
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import CaseCandidate, ImportAuditLog, ImportBatch, ImportLink, ImportRow
from ..schemas.imports import ImportBatchCreate, ImportBatchDetailOut, ImportBatchOut, ImportPreviewOut, ImportRowOut, ImportSummary
from ..services.imports import ALIASES, CANONICAL, commit_preview, preview_csv

router = APIRouter(prefix="/api/imports", tags=["imports"])
DEMO_BUNDLE_DIR = Path(__file__).resolve().parents[1] / "demo_import_bundle"
DEMO_BUNDLE_FILES = ("orders.csv", "shipment_events.csv", "customer_messages.csv", "refund_requests.csv")

def summary(batch): return ImportSummary(total_rows=batch.total_rows, valid_rows=batch.valid_rows, warning_rows=batch.warning_rows, rejected_rows=batch.rejected_rows, duplicate_rows=batch.duplicate_rows, unmatched_rows=batch.unmatched_rows)
def batch_out(batch, reused=False): return ImportBatchOut(batch_id=batch.id, status=batch.status, data_type=batch.data_type, sha256=batch.sha256, idempotent_reuse=reused, summary=summary(batch))
def get_batch_or_404(batch_id, db):
    batch = db.get(ImportBatch, batch_id)
    if not batch: raise HTTPException(status_code=404, detail="Import batch not found")
    return batch
def safe_cell(value):
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@")) else text
def link_view(link):
    return {"id":link.id,"source":{"type":link.source_record_type,"id":link.source_record_id,"version":link.source_record_version},"target":({"type":link.target_record_type,"id":link.target_record_id,"version":link.target_record_version} if link.target_record_id else None),"relationship_type":link.relationship_type,"linkage_method":link.linkage_method,"linkage_status":link.linkage_status,"import_batch_id":link.import_batch_id,"audit_metadata":link.audit_metadata_json,"created_at":link.created_at.isoformat()}
def candidate_view(candidate, db):
    evidence_ids={item.get("link_id") for item in (candidate.current_evidence_json or {}).get("links", [])}
    direct_links=db.query(ImportLink).filter(ImportLink.source_record_id==candidate.refund_request_id).all()
    links=direct_links + ([db.get(ImportLink, link_id) for link_id in evidence_ids] if evidence_ids else [])
    links=[link for link in links if link is not None]
    return {"id":candidate.id,"status":candidate.status,"refund_request":{"id":candidate.refund_request_id,"version":candidate.refund_request_version,"reference":candidate.refund_request_reference},"order":{"id":candidate.order_id,"version":candidate.order_version},"current_evidence":candidate.current_evidence_json,"links":[link_view(x) for x in links],"blocking_reason":candidate.blocking_reason,"import_batch_id":candidate.import_batch_id,"created_at":candidate.created_at.isoformat()}

@router.get("/unresolved")
def unresolved(db: Session = Depends(get_db)):
    rows=db.query(ImportLink).filter(ImportLink.linkage_status.in_(("ambiguous","unmatched","conflicting"))).order_by(ImportLink.created_at.desc()).all()
    return [link_view(x) for x in rows]

@router.get("/links")
def links(batch_id: str | None = None, db: Session = Depends(get_db)):
    query=db.query(ImportLink)
    if batch_id: query=query.filter_by(import_batch_id=batch_id)
    return [link_view(x) for x in query.order_by(ImportLink.created_at,ImportLink.id).all()]

@router.get("/candidates")
def candidates(db: Session = Depends(get_db)):
    return [candidate_view(x,db) for x in db.query(CaseCandidate).filter_by(status="active").order_by(CaseCandidate.created_at).all()]

@router.get("/candidates/{candidate_id}")
def candidate(candidate_id: str, db: Session = Depends(get_db)):
    found=db.get(CaseCandidate,candidate_id)
    if not found: raise HTTPException(status_code=404, detail="Case Candidate not found")
    return candidate_view(found,db)

@router.post("/batches/preview", response_model=ImportPreviewOut, status_code=status.HTTP_201_CREATED)
async def preview_upload(data_type: str = Form(...), file: UploadFile = File(...), column_mapping: str | None = Form(None), idempotency_key: str | None = Form(None), db: Session = Depends(get_db)):
    if data_type not in CANONICAL: raise HTTPException(status_code=422, detail="Unsupported import data type")
    raw = await file.read(1_000_001)
    try: mapping = json.loads(column_mapping) if column_mapping else None
    except json.JSONDecodeError as exc: raise HTTPException(status_code=422, detail="column_mapping must be a JSON object") from exc
    if mapping is not None and (not isinstance(mapping, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in mapping.items())): raise HTTPException(status_code=422, detail="column_mapping must be a string-to-string object")
    try: batch = preview_csv(db, data_type=data_type, filename=file.filename or "upload.csv", raw_bytes=raw, mapping=mapping, idempotency_key=idempotency_key)
    except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc
    rows = db.query(ImportRow).filter_by(import_batch_id=batch.id).order_by(ImportRow.source_row_number).limit(5).all(); resolved = batch.column_mapping_json or {}
    return ImportPreviewOut(**batch_out(batch).model_dump(), column_mapping=resolved, sample_rows=[r.normalized_row_json or r.raw_row_json for r in rows], unrecognized_columns=[header for header, target in resolved.items() if target not in CANONICAL[data_type]])

@router.post("/batches", response_model=ImportBatchOut, status_code=status.HTTP_201_CREATED)
def create_batch(payload: ImportBatchCreate, db: Session = Depends(get_db)):
    try: batch = preview_csv(db, data_type=payload.data_type, filename=payload.filename, raw_bytes=payload.csv_content.encode("utf-8"), idempotency_key=payload.idempotency_key)
    except ValueError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc
    return batch_out(batch)

@router.post("/batches/{batch_id}/commit", response_model=ImportBatchOut)
def commit_batch(batch_id: str, db: Session = Depends(get_db)):
    try: batch, reused = commit_preview(db, batch_id)
    except ValueError as exc: raise HTTPException(status_code=404 if str(exc) == "Import batch not found" else 409, detail=str(exc)) from exc
    return batch_out(batch, reused)

@router.get("/batches/{batch_id}", response_model=ImportBatchDetailOut)
def get_batch(batch_id: str, db: Session = Depends(get_db)):
    batch = get_batch_or_404(batch_id, db)
    return ImportBatchDetailOut(batch_id=batch.id, status=batch.status, data_type=batch.data_type, filename=batch.original_filename, sha256=batch.sha256, data_classification=batch.data_classification, summary=summary(batch))

@router.get("/batches/{batch_id}/rows", response_model=list[ImportRowOut])
def get_rows(batch_id: str, status: str | None = None, db: Session = Depends(get_db)):
    get_batch_or_404(batch_id, db); query = db.query(ImportRow).filter_by(import_batch_id=batch_id)
    if status: query = query.filter_by(row_status=status)
    return [ImportRowOut(source_row_number=row.source_row_number, row_status=row.row_status, errors=row.validation_errors_json or [], warnings=row.validation_warnings_json or [], normalized_row=row.normalized_row_json) for row in query.order_by(ImportRow.source_row_number)]

@router.get("/batches/{batch_id}/audit-logs")
def get_audit(batch_id: str, db: Session = Depends(get_db)):
    get_batch_or_404(batch_id, db)
    return [{"id": x.id, "action": x.action, "payload_json": x.payload_json, "created_at": x.created_at.isoformat()} for x in db.query(ImportAuditLog).filter_by(import_batch_id=batch_id).order_by(ImportAuditLog.id)]

@router.get("/batches/{batch_id}/error-report.csv")
def error_report(batch_id: str, status_filter: str = "rejected", db: Session = Depends(get_db)):
    batch = get_batch_or_404(batch_id, db); statuses = ("rejected", "warning") if status_filter == "all" else (status_filter,)
    rows = db.query(ImportRow).filter(ImportRow.import_batch_id == batch.id, ImportRow.row_status.in_(statuses)).order_by(ImportRow.source_row_number).all(); fields = sorted(CANONICAL[batch.data_type]); output = io.StringIO(); writer = csv.DictWriter(output, fieldnames=["source_row_number", "row_status", "errors", "warnings", *fields]); writer.writeheader()
    for row in rows:
        safe = row.raw_row_json or {}; writer.writerow({"source_row_number": row.source_row_number, "row_status": row.row_status, "errors": json.dumps(row.validation_errors_json or []), "warnings": json.dumps(row.validation_warnings_json or []), **{field: safe_cell(safe.get(field)) for field in fields}})
    return Response(output.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{batch.id}-{status_filter}-report.csv"'})

@router.get("/templates/{data_type}.csv")
def template(data_type: str):
    if data_type not in CANONICAL: raise HTTPException(status_code=404, detail="Template not found")
    output = io.StringIO(); csv.writer(output).writerow(sorted(CANONICAL[data_type]))
    return Response(output.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{data_type}.csv"'})

@router.get("/demo-bundle")
def demo_bundle_manifest():
    """Downloadable fixtures only; callers must still Preview then Commit them."""
    return {"data_classification":"anonymised_or_synthetic_only","import_order":list(DEMO_BUNDLE_FILES),"files":[{"filename":name,"data_type":name.removesuffix(".csv"),"download_url":f"/api/imports/demo-bundle/{name}"} for name in DEMO_BUNDLE_FILES],"expected_results":{"linked":"SHP-DEMO-LINK and RFD-DEMO-LINK","unmatched":"SHP-DEMO-UNMATCHED","ambiguous":"MSG-DEMO-AMB","conflicting":"SHP-DEMO-CONFLICT"},"note":"Download each CSV, then use the normal Upload → Map columns → Preview → Confirm import workflow. This endpoint never writes data."}

@router.get("/demo-bundle/{filename}")
def download_demo_bundle_file(filename: str):
    if filename not in DEMO_BUNDLE_FILES: raise HTTPException(status_code=404, detail="Demo bundle file not found")
    path=DEMO_BUNDLE_DIR / filename
    if not path.is_file(): raise HTTPException(status_code=404, detail="Demo bundle file is unavailable")
    return FileResponse(path, media_type="text/csv", filename=filename)
