"""Sign-up approval (deployment, 2026-12-01): with ``HMAP_SIGNUP_APPROVER`` set, a new account waits until the team
lead approves it from an emailed link. ``users.approval_hash`` is the sha256 of that link's token (the token itself is
never stored); NULL means approved, so every existing account stays usable.

Revision ID: 012
Revises: 011
Create Date: 2026-12-01
"""

from collections.abc import Sequence

from alembic import op

revision: str = "012"
down_revision: str | None = "011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN approval_hash varchar(64)")
    op.execute("CREATE UNIQUE INDEX ux_users_approval ON users (approval_hash)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ux_users_approval")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS approval_hash")
