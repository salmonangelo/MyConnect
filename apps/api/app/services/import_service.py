import csv
import io
import json
from typing import Any

import openpyxl
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ActorContext
from app.core.errors import ForbiddenError, NotFoundError, ValidationDomainError
from app.core.permissions import ROLE_BRANCH_ADMIN, ROLE_SUPER_ADMIN
from app.core.phone import normalize_e164
from app.core.redis import get_async_redis
from app.core.security import generate_opaque_token
from app.models.base import utc_now
from app.models.crm import Customer, Lead, LeadActivity
from app.models.operations import ImportError, ImportJob
from app.models.organization import Branch, TeamMember
from app.repositories.scope import resolve_branch_id_for_write
from app.schemas.crm import (
    ImportConfirmRequest,
    ImportErrorResponse,
    ImportJobResponse,
    ImportPreviewResponse,
    ImportPreviewRow,
)
from app.services.audit_service import write_audit_log
from app.services.csv_security import has_formula_prefix, sanitize_import_text

MAX_IMPORT_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_IMPORT_ROWS = 10000
_IN_MEMORY_IMPORT_CACHE: dict[str, dict[str, Any]] = {}

HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "full_name": ("full_name", "name", "customer_name", "lead_name", "contact_name"),
    "phone": ("phone", "phone_number", "mobile", "mobile_number", "phone_e164", "contact"),
    "email": ("email", "email_address", "mail"),
    "company": ("company", "organization", "business", "company_name"),
    "city": ("city", "location", "region"),
    "source": ("source", "lead_source", "campaign"),
    "priority": ("priority", "urgency"),
    "notes": ("notes", "remarks", "comment", "comments"),
}


def _suggest_mapping(headers: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    lower_headers = {h.strip().lower(): h for h in headers if h}
    for canonical, aliases in HEADER_ALIASES.items():
        for alias in aliases:
            if alias in lower_headers:
                mapping[canonical] = lower_headers[alias]
                break
    return mapping


def _parse_spreadsheet_bytes(filename: str, content: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    lower = filename.lower()
    if lower.endswith(".csv"):
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValidationDomainError("CSV file must be valid UTF-8") from exc
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise ValidationDomainError("CSV file has no header row")
        headers = [h.strip() for h in reader.fieldnames if h is not None]
        rows = [
            {k.strip(): v for k, v in row.items() if k is not None}
            for row in reader
        ]
        return headers, rows

    if lower.endswith(".xlsx"):
        try:
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            ws = wb.active
            row_iter = ws.iter_rows(values_only=True)
            header_raw = next(row_iter, None)
            if not header_raw:
                raise ValidationDomainError("Excel file has no header row")
            headers = [str(h).strip() if h is not None else "" for h in header_raw]
            rows: list[dict[str, Any]] = []
            for values in row_iter:
                if all(v is None or str(v).strip() == "" for v in values):
                    continue
                row_dict = {
                    headers[idx]: ("" if idx >= len(values) or values[idx] is None else str(values[idx]))
                    for idx in range(len(headers))
                    if headers[idx]
                }
                rows.append(row_dict)
            wb.close()
            return [h for h in headers if h], rows
        except ValidationDomainError:
            raise
        except Exception as exc:
            raise ValidationDomainError(f"Invalid Excel (.xlsx) file: {exc}") from exc

    raise ValidationDomainError("Unsupported file type. Only .csv and .xlsx files are accepted.")


async def preview_import(
    db: AsyncSession,
    actor: ActorContext,
    *,
    filename: str,
    content: bytes,
) -> ImportPreviewResponse:
    if actor.role not in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN):
        raise ForbiddenError("Only Super Admin or Branch Admin can import leads")
    if len(content) == 0:
        raise ValidationDomainError("Uploaded file is empty")
    if len(content) > MAX_IMPORT_BYTES:
        raise ValidationDomainError("Uploaded file exceeds 5MB limit")

    headers, raw_rows = _parse_spreadsheet_bytes(filename, content)
    if len(raw_rows) > MAX_IMPORT_ROWS:
        raise ValidationDomainError(f"Import exceeds maximum {MAX_IMPORT_ROWS} rows per batch")

    mapping = _suggest_mapping(headers)
    existing_phones = set(
        (
            await db.execute(
                select(Customer.phone_e164).where(Customer.organization_id == actor.organization_id)
            )
        )
        .scalars()
        .all()
    )

    seen_in_file: set[str] = set()
    valid_count = 0
    duplicate_count = 0
    error_count = 0
    preview_rows: list[ImportPreviewRow] = []

    for idx, row in enumerate(raw_rows, start=1):
        name_col = mapping.get("full_name", "full_name")
        phone_col = mapping.get("phone", "phone")
        raw_name = row.get(name_col)
        raw_phone = row.get(phone_col)

        safe_name = sanitize_import_text(raw_name)
        error_msg: str | None = None
        phone_e164: str | None = None
        row_status = "valid"

        if not safe_name:
            error_msg = "Missing full_name"
        elif raw_name and has_formula_prefix(str(raw_name)):
            # Formula text neutralized; check phone next
            pass

        if not error_msg:
            try:
                phone_e164 = normalize_e164(str(raw_phone or ""))
            except ValidationDomainError as exc:
                error_msg = str(exc.detail)

        if error_msg:
            row_status = "error"
            error_count += 1
        elif phone_e164 in existing_phones or phone_e164 in seen_in_file:
            row_status = "duplicate"
            duplicate_count += 1
        else:
            seen_in_file.add(phone_e164)  # type: ignore[arg-type]
            valid_count += 1

        if idx <= 25:
            preview_rows.append(
                ImportPreviewRow(
                    row_number=idx,
                    full_name=safe_name,
                    phone_raw=str(raw_phone) if raw_phone is not None else None,
                    phone_e164=phone_e164,
                    email=sanitize_import_text(row.get(mapping.get("email", "email"))),
                    company=sanitize_import_text(row.get(mapping.get("company", "company"))),
                    city=sanitize_import_text(row.get(mapping.get("city", "city"))),
                    source=sanitize_import_text(row.get(mapping.get("source", "source"))),
                    priority=sanitize_import_text(row.get(mapping.get("priority", "priority"))),
                    status=row_status,  # type: ignore[arg-type]
                    error=error_msg,
                )
            )

    token = generate_opaque_token(24)
    cache_payload = json.dumps({
        "org_id": actor.organization_id,
        "user_id": actor.user_id,
        "filename": filename,
        "file_size_bytes": len(content),
        "headers": headers,
        "mapping": mapping,
        "rows": raw_rows,
    })
    try:
        redis = get_async_redis()
        await redis.setex(f"import_preview:{token}", 900, cache_payload)
    except Exception:
        _IN_MEMORY_IMPORT_CACHE[token] = json.loads(cache_payload)

    return ImportPreviewResponse(
        filename=filename,
        file_size_bytes=len(content),
        detected_headers=headers,
        suggested_mapping=mapping,
        total_rows=len(raw_rows),
        valid_count=valid_count,
        duplicate_count=duplicate_count,
        error_count=error_count,
        preview_rows=preview_rows,
        import_token=token,
    )


async def confirm_import(
    db: AsyncSession, actor: ActorContext, payload: ImportConfirmRequest
) -> ImportJobResponse:
    if actor.role not in (ROLE_SUPER_ADMIN, ROLE_BRANCH_ADMIN):
        raise ForbiddenError("Only Super Admin or Branch Admin can confirm imports")

    branch_id = resolve_branch_id_for_write(actor, payload.branch_id)
    branch = (
        await db.execute(
            select(Branch).where(Branch.id == branch_id, Branch.organization_id == actor.organization_id)
        )
    ).scalar_one_or_none()
    if not branch:
        raise NotFoundError("Branch not found")

    cached: dict[str, Any] | None = None
    try:
        redis = get_async_redis()
        raw = await redis.getdel(f"import_preview:{payload.import_token}")
        if raw:
            cached = json.loads(raw)
    except Exception:
        cached = _IN_MEMORY_IMPORT_CACHE.pop(payload.import_token, None)

    if not cached:
        cached = _IN_MEMORY_IMPORT_CACHE.pop(payload.import_token, None)

    if not cached or cached.get("org_id") != actor.organization_id:
        raise NotFoundError("Import preview token expired or not found")

    mapping = payload.column_mapping or cached["mapping"]
    raw_rows: list[dict[str, Any]] = cached["rows"]

    team_id: str | None = None
    assigned_user_id: str | None = None
    if payload.assign_to_user_id:
        from app.models.auth import User

        assignee = (
            await db.execute(
                select(User).where(
                    User.id == payload.assign_to_user_id,
                    User.organization_id == actor.organization_id,
                    User.branch_id == branch_id,
                    User.is_active.is_(True),
                )
            )
        ).scalar_one_or_none()
        if not assignee:
            raise ValidationDomainError("Assignee must be an active user in the target branch")
        assigned_user_id = assignee.id
        team_id = (
            await db.execute(
                select(TeamMember.team_id)
                .where(
                    TeamMember.user_id == assignee.id,
                    TeamMember.organization_id == actor.organization_id,
                )
                .limit(1)
            )
        ).scalar_one_or_none()

    job = ImportJob(
        organization_id=actor.organization_id,
        branch_id=branch_id,
        uploaded_by_user_id=actor.user_id,
        filename=cached["filename"],
        file_size_bytes=cached["file_size_bytes"],
        status="processing",
        total_rows=len(raw_rows),
        column_mapping_json=mapping,
    )
    db.add(job)
    await db.flush()

    existing_customers = {
        c.phone_e164: c
        for c in (
            await db.execute(
                select(Customer).where(Customer.organization_id == actor.organization_id)
            )
        )
        .scalars()
        .all()
    }

    created_count = 0
    duplicate_count = 0
    error_count = 0
    error_items: list[ImportErrorResponse] = []

    for idx, row in enumerate(raw_rows, start=1):
        raw_name = row.get(mapping.get("full_name", "full_name"))
        raw_phone = row.get(mapping.get("phone", "phone"))
        safe_name = sanitize_import_text(raw_name)

        if not safe_name:
            err = ImportError(
                organization_id=actor.organization_id,
                import_id=job.id,
                row_number=idx,
                raw_row_json=row,
                error_message="Missing full_name",
            )
            db.add(err)
            error_count += 1
            error_items.append(
                ImportErrorResponse(row_number=idx, raw_row_json=row, error_message="Missing full_name")
            )
            continue

        try:
            phone_e164 = normalize_e164(str(raw_phone or ""))
        except ValidationDomainError as exc:
            err = ImportError(
                organization_id=actor.organization_id,
                import_id=job.id,
                row_number=idx,
                raw_row_json=row,
                error_message=exc.detail,
            )
            db.add(err)
            error_count += 1
            error_items.append(
                ImportErrorResponse(row_number=idx, raw_row_json=row, error_message=exc.detail)
            )
            continue

        try:
            async with db.begin_nested():
                customer = existing_customers.get(phone_e164)
                if customer:
                    duplicate_count += 1
                    if payload.skip_duplicates:
                        continue
                else:
                    email_val = sanitize_import_text(row.get(mapping.get("email", "email")))
                    company_val = sanitize_import_text(row.get(mapping.get("company", "company")))
                    city_val = sanitize_import_text(row.get(mapping.get("city", "city")))
                    customer = Customer(
                        organization_id=actor.organization_id,
                        full_name=safe_name[:160],
                        phone_e164=phone_e164,
                        email=email_val[:190] if email_val else None,
                        company=company_val[:160] if company_val else None,
                        city=city_val[:100] if city_val else None,
                    )
                    db.add(customer)
                    await db.flush()
                    existing_customers[phone_e164] = customer

                raw_priority = (
                    sanitize_import_text(row.get(mapping.get("priority", "priority"))) or "medium"
                ).lower()
                priority = (
                    raw_priority if raw_priority in ("low", "medium", "high", "urgent") else "medium"
                )
                source = sanitize_import_text(row.get(mapping.get("source", "source"))) or "csv_import"
                notes = sanitize_import_text(row.get(mapping.get("notes", "notes")))

                lead = Lead(
                    organization_id=actor.organization_id,
                    branch_id=branch_id,
                    team_id=team_id,
                    customer_id=customer.id,
                    assigned_to_user_id=assigned_user_id,
                    source=source[:64],
                    status="Assigned" if assigned_user_id else "New",
                    priority=priority,
                    notes=notes,
                )
                db.add(lead)
                await db.flush()
                db.add(
                    LeadActivity(
                        organization_id=actor.organization_id,
                        branch_id=branch_id,
                        lead_id=lead.id,
                        customer_id=customer.id,
                        actor_user_id=actor.user_id,
                        activity_type="lead_created",
                        summary=f"Imported from {job.filename} (row {idx})"[:500],
                    )
                )
                created_count += 1
        except Exception as row_exc:
            db.add(
                ImportError(
                    organization_id=actor.organization_id,
                    import_id=job.id,
                    row_number=idx,
                    raw_row_json=row,
                    error_message=str(row_exc)[:500],
                )
            )
            error_count += 1
            error_items.append(
                ImportErrorResponse(row_number=idx, raw_row_json=row, error_message=str(row_exc)[:500])
            )

    job.created_count = created_count
    job.duplicate_count = duplicate_count
    job.error_count = error_count
    job.status = "completed_with_errors" if error_count > 0 else "completed"
    job.completed_at = utc_now()

    await write_audit_log(
        db,
        organization_id=actor.organization_id,
        branch_id=branch_id,
        actor_user_id=actor.user_id,
        action="lead.imported",
        resource_type="import_job",
        resource_id=job.id,
        ip_address=actor.ip_address,
        metadata={
            "filename": job.filename,
            "created": created_count,
            "duplicates": duplicate_count,
            "errors": error_count,
        },
    )
    await db.commit()

    return ImportJobResponse(
        id=job.id,
        organization_id=job.organization_id,
        branch_id=job.branch_id,
        filename=job.filename,
        file_size_bytes=job.file_size_bytes,
        status=job.status,
        total_rows=job.total_rows,
        created_count=job.created_count,
        duplicate_count=job.duplicate_count,
        error_count=job.error_count,
        created_at=job.created_at,
        completed_at=job.completed_at,
        errors=error_items[:50],
    )


async def get_import_job(db: AsyncSession, actor: ActorContext, import_id: str) -> ImportJobResponse:
    stmt = select(ImportJob).where(
        ImportJob.id == import_id,
        ImportJob.organization_id == actor.organization_id,
    )
    if actor.role == ROLE_BRANCH_ADMIN:
        stmt = stmt.where(ImportJob.branch_id == actor.branch_id)
    elif actor.role != ROLE_SUPER_ADMIN:
        raise ForbiddenError("Insufficient privileges to view imports")

    job = (await db.execute(stmt)).scalar_one_or_none()
    if not job:
        raise NotFoundError("Import job not found")

    errs = (
        await db.execute(
            select(ImportError)
            .where(ImportError.import_id == job.id)
            .order_by(ImportError.row_number.asc())
            .limit(100)
        )
    ).scalars().all()

    return ImportJobResponse(
        id=job.id,
        organization_id=job.organization_id,
        branch_id=job.branch_id,
        filename=job.filename,
        file_size_bytes=job.file_size_bytes,
        status=job.status,
        total_rows=job.total_rows,
        created_count=job.created_count,
        duplicate_count=job.duplicate_count,
        error_count=job.error_count,
        created_at=job.created_at,
        completed_at=job.completed_at,
        errors=[
            ImportErrorResponse(
                row_number=e.row_number,
                raw_row_json=e.raw_row_json,
                error_message=e.error_message,
            )
            for e in errs
        ],
    )


async def list_import_jobs(db: AsyncSession, actor: ActorContext) -> list[ImportJobResponse]:
    stmt = select(ImportJob).where(ImportJob.organization_id == actor.organization_id)
    if actor.role == ROLE_BRANCH_ADMIN:
        stmt = stmt.where(ImportJob.branch_id == actor.branch_id)
    elif actor.role != ROLE_SUPER_ADMIN:
        raise ForbiddenError("Insufficient privileges to view imports")

    jobs = (await db.execute(stmt.order_by(ImportJob.created_at.desc()).limit(50))).scalars().all()
    return [
        ImportJobResponse(
            id=j.id,
            organization_id=j.organization_id,
            branch_id=j.branch_id,
            filename=j.filename,
            file_size_bytes=j.file_size_bytes,
            status=j.status,
            total_rows=j.total_rows,
            created_count=j.created_count,
            duplicate_count=j.duplicate_count,
            error_count=j.error_count,
            created_at=j.created_at,
            completed_at=j.completed_at,
            errors=[],
        )
        for j in jobs
    ]
