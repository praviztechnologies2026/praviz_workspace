"""Unit tests for PRAVIZ WORKSPACE security, RBAC, and upload validation helpers."""

from app.core.permissions import ALL_PERMISSIONS, FOUNDER_ROLES, ROLE_PERMISSION_MAP, RoleCode
from app.core.security import hash_password, hash_token, verify_password
from app.core.storage import sanitize_filename, validate_magic_bytes
from app.models.enums import TaskStatus, TicketStatus


def test_argon2id_password_roundtrip():
    raw = "Praviz#Test!2026"
    digest = hash_password(raw)
    assert digest.startswith("$argon2id$")
    assert verify_password(raw, digest) is True
    assert verify_password("wrong-password", digest) is False


def test_token_hash_deterministic():
    assert hash_token("abc") == hash_token("abc")
    assert hash_token("abc") != hash_token("xyz")


def test_founders_have_full_permissions():
    assert RoleCode.CTO in FOUNDER_ROLES
    assert RoleCode.COO in FOUNDER_ROLES
    assert set(ROLE_PERMISSION_MAP[RoleCode.CTO]) == set(ALL_PERMISSIONS)
    assert set(ROLE_PERMISSION_MAP[RoleCode.COO]) == set(ALL_PERMISSIONS)


def test_status_enums_complete():
    assert len(TaskStatus) == 10
    assert TicketStatus.ESCALATED.value == "escalated"
    assert TicketStatus.REOPENED.value == "reopened"


def test_filename_sanitization_and_magic_bytes():
    assert ".." not in sanitize_filename("../../etc/passwd")
    assert validate_magic_bytes("pdf", b"%PDF-1.7\n") is True
    assert validate_magic_bytes("pdf", b"NOTAPDF!") is False
