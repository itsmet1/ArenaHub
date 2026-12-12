"""Username rules shared by sign-up and the demo-data seed.

Migration 0002 keeps its own frozen copy of `username_from_email`: migrations must not change
behaviour when app code evolves.
"""
import re

USERNAME_MIN = 3
USERNAME_MAX = 30


def username_from_email(email: str, taken: set[str]) -> str:
    """Letters, digits, dots, underscores and hyphens; 3–30 characters; unique (case-insensitive).

    `taken` holds the lowercase usernames already in use and is updated with the result.
    """
    base = re.sub(r"[^A-Za-z0-9._-]", "", email.split("@", 1)[0])[:USERNAME_MAX] or "user"
    if len(base) < USERNAME_MIN:
        base = (base + "_user")[:USERNAME_MAX]
    candidate, n = base, 1
    while candidate.lower() in taken:
        n += 1
        suffix = str(n)
        candidate = base[: USERNAME_MAX - len(suffix)] + suffix
    taken.add(candidate.lower())
    return candidate
