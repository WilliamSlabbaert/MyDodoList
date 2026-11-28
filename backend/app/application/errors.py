"""Application layer: errors raised by use cases. main.py maps them to HTTP status codes."""


class NotFoundError(Exception):
    pass
