"""ICT BMC OBRS v1.0 SRS Baseline Schema (60 SRS tables + 6 support tables + PostgreSQL RLS).

Revision ID: 20261210_0001
Revises:
Create Date: 2026-12-10 00:00:00
"""

from typing import Sequence, Union
from alembic import op

from app.core.database import Base
import app.models  # noqa: F401

revision: str = "20261210_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)

    # SEC-01: Enable PostgreSQL Row-Level Security tenant isolation policies when running on PostgreSQL
    if bind.dialect.name == "postgresql":
        for table_name in Base.metadata.tables:
            op.execute(f'ALTER TABLE "{table_name}" ENABLE ROW LEVEL SECURITY;')
            op.execute(f'DROP POLICY IF EXISTS tenant_isolation_policy ON "{table_name}";')
            op.execute(
                f"""
                CREATE POLICY tenant_isolation_policy ON "{table_name}"
                USING (
                    current_setting('app.current_tenant_id', true) IS NULL
                    OR current_setting('app.current_tenant_id', true) = ''
                    OR tenant_id::text = current_setting('app.current_tenant_id', true)
                );
                """
            )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind, checkfirst=True)
