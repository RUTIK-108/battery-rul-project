"""Service-level errors. main.py maps them to HTTP status codes."""


class NotFoundError(Exception):
    """-> 404"""


class ConflictError(Exception):
    """-> 409 (the request is valid but clashes with the current state)"""
