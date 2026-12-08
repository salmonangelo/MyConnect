import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Base,
    Organization,
    TelephonyConfig,
    TelephonyNumber,
)

REQUIRED_TABLES = {
    "organizations",
    "branches",
    "roles",
    "permissions",
    "role_permissions",
    "users",
    "employee_profiles",
    "teams",
    "team_members",
    "telephony_configs",
    "telephony_numbers",
    "customers",
    "leads",
    "lead_activities",
    "calls",
    "call_legs",
    "call_recordings",
    "call_dispositions",
    "follow_ups",
    "call_events",
    "imports",
    "import_errors",
    "notifications",
    "audit_logs",
}


def test_metadata_contains_all_24_required_tables():
    actual = set(Base.metadata.tables.keys())
    missing = REQUIRED_TABLES - actual
    assert not missing, f"Missing required tables: {missing}"
    assert "branch_id" not in Base.metadata.tables["telephony_configs"].columns
    assert "branch_id" not in Base.metadata.tables["telephony_numbers"].columns


@pytest.mark.asyncio
async def test_mysql_two_number_active_slot_constraint(db_session: AsyncSession):
    org = Organization(name="Acme Telecall", slug="acme-telecall")
    db_session.add(org)
    await db_session.flush()

    cfg = TelephonyConfig(organization_id=org.id, provider_type="simulator")
    db_session.add(cfg)
    await db_session.flush()
    org_id = org.id
    cfg_id = cfg.id

    num_in = TelephonyNumber(
        organization_id=org_id,
        telephony_config_id=cfg_id,
        direction="incoming",
        phone_e164="+918012345670",
        is_active=True,
    )
    num_out = TelephonyNumber(
        organization_id=org_id,
        telephony_config_id=cfg_id,
        direction="outgoing",
        phone_e164="+918012345671",
        is_active=True,
    )
    db_session.add_all([num_in, num_out])
    await db_session.commit()

    # Attempt to insert a 2nd active incoming number must fail MySQL unique generated slot
    num_in_2 = TelephonyNumber(
        organization_id=org_id,
        telephony_config_id=cfg_id,
        direction="incoming",
        phone_e164="+918012345672",
        is_active=True,
    )
    db_session.add(num_in_2)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    # Deactivating num_in allows rotating to a new incoming number while preserving history
    from sqlalchemy import select

    loaded_in = (
        await db_session.execute(
            select(TelephonyNumber).where(
                TelephonyNumber.organization_id == org_id,
                TelephonyNumber.direction == "incoming",
                TelephonyNumber.is_active.is_(True),
            )
        )
    ).scalar_one()
    loaded_in.is_active = False
    await db_session.flush()
    num_in_rotated = TelephonyNumber(
        organization_id=org_id,
        telephony_config_id=cfg_id,
        direction="incoming",
        phone_e164="+918012345673",
        is_active=True,
    )
    db_session.add(num_in_rotated)
    await db_session.commit()
