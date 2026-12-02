class DomainError(Exception):
    """Base class for errors raised by business rules."""


class NotFoundError(DomainError):
    """The requested entity does not exist."""


class ConflictError(DomainError):
    """The operation conflicts with existing data (duplicate, entity in use, seat taken)."""
