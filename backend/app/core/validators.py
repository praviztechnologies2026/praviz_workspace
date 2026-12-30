"""Shared Pydantic validators (supports both public domains and internal .local domains)."""

import re
from typing import Annotated

from pydantic import AfterValidator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_email_address(value: str) -> str:
    cleaned = (value or "").strip().lower()
    if len(cleaned) > 254 or not _EMAIL_RE.match(cleaned):
        raise ValueError("Please enter a valid email address.")
    return cleaned


WorkspaceEmail = Annotated[str, AfterValidator(validate_email_address)]
