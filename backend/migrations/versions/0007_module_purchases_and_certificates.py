"""Add individual module purchases (units.price_tzs, payments.unit_id, unit_entitlements)
and certificates table.

Revision ID: 0007_modules_and_certificates
Revises: 0006_kua_ai_conversations
Create Date: 2026-12-05 10:42:00+03:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_modules_and_certificates"
down_revision: str | Sequence[str] | None = "0006_kua_ai_conversations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("units", sa.Column("price_tzs", sa.BigInteger(), nullable=True))
    op.create_check_constraint(
        "unit_price_tzs_minimum",
        "units",
        "price_tzs IS NULL OR price_tzs >= 500",
    )

    op.add_column("payments", sa.Column("unit_id", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_payments_unit_id"), "payments", ["unit_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_payments_unit_id_units"),
        "payments",
        "units",
        ["unit_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_table(
        "unit_entitlements",
        sa.Column("learner_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("unit_id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=True),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["learner_id"],
            ["users.id"],
            name=op.f("fk_unit_entitlements_learner_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["course_versions.id"],
            name=op.f("fk_unit_entitlements_version_id_course_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["unit_id"],
            ["units.id"],
            name=op.f("fk_unit_entitlements_unit_id_units"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
            name=op.f("fk_unit_entitlements_payment_id_payments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_unit_entitlements")),
        sa.UniqueConstraint("learner_id", "unit_id", name="uq_unit_entitlements_learner_unit"),
    )
    op.create_index(
        op.f("ix_unit_entitlements_learner_id"), "unit_entitlements", ["learner_id"], unique=False
    )
    op.create_index(
        op.f("ix_unit_entitlements_version_id"), "unit_entitlements", ["version_id"], unique=False
    )
    op.create_index(
        op.f("ix_unit_entitlements_unit_id"), "unit_entitlements", ["unit_id"], unique=False
    )
    op.create_index(
        op.f("ix_unit_entitlements_payment_id"), "unit_entitlements", ["payment_id"], unique=False
    )

    op.create_table(
        "certificates",
        sa.Column("certificate_code", sa.String(length=40), nullable=False),
        sa.Column("enrollment_id", sa.Uuid(), nullable=False),
        sa.Column("learner_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("learner_name", sa.String(length=200), nullable=False),
        sa.Column("course_title", sa.String(length=200), nullable=False),
        sa.Column(
            "issued_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["enrollments.id"],
            name=op.f("fk_certificates_enrollment_id_enrollments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["learner_id"],
            ["users.id"],
            name=op.f("fk_certificates_learner_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["course_versions.id"],
            name=op.f("fk_certificates_version_id_course_versions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_certificates")),
    )
    op.create_index(
        op.f("ix_certificates_certificate_code"), "certificates", ["certificate_code"], unique=True
    )
    op.create_index(
        op.f("ix_certificates_enrollment_id"), "certificates", ["enrollment_id"], unique=True
    )
    op.create_index(
        op.f("ix_certificates_learner_id"), "certificates", ["learner_id"], unique=False
    )
    op.create_index(
        op.f("ix_certificates_version_id"), "certificates", ["version_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_certificates_version_id"), table_name="certificates")
    op.drop_index(op.f("ix_certificates_learner_id"), table_name="certificates")
    op.drop_index(op.f("ix_certificates_enrollment_id"), table_name="certificates")
    op.drop_index(op.f("ix_certificates_certificate_code"), table_name="certificates")
    op.drop_table("certificates")

    op.drop_index(op.f("ix_unit_entitlements_payment_id"), table_name="unit_entitlements")
    op.drop_index(op.f("ix_unit_entitlements_unit_id"), table_name="unit_entitlements")
    op.drop_index(op.f("ix_unit_entitlements_version_id"), table_name="unit_entitlements")
    op.drop_index(op.f("ix_unit_entitlements_learner_id"), table_name="unit_entitlements")
    op.drop_table("unit_entitlements")

    op.drop_constraint(op.f("fk_payments_unit_id_units"), "payments", type_="foreignkey")
    op.drop_index(op.f("ix_payments_unit_id"), table_name="payments")
    op.drop_column("payments", "unit_id")

    op.drop_constraint(op.f("ck_units_unit_price_tzs_minimum"), "units", type_="check")
    op.drop_column("units", "price_tzs")
