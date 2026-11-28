"""Application layer: errors raised by use cases. main.py maps them to HTTP status codes."""


class NotFoundError(Exception):
    """-> 404"""


class InvalidInputError(Exception):
    """A business rule rejected the input (beyond what the API schema can check). -> 422"""
