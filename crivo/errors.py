"""Domain errors. All subclass ValueError so existing callers keep working."""


class CrivoError(ValueError):
    """A request the review domain cannot accept."""


class NotFound(CrivoError):
    """A run, record or document does not exist in the requested scope."""


class Conflict(CrivoError):
    """The stored state changed since the caller last read it."""
