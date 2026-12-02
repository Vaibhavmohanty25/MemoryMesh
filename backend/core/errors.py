class SourceConflict(Exception):
    """An existing source ID has different provenance metadata."""


class StorageUnavailable(Exception):
    """Database access failed; details must not be returned to callers."""


class DisputeNotFound(Exception):
    """A dispute or one of its claims could not be found."""


class IneligibleDispute(Exception):
    """The stored claims cannot be recorded as a dispute."""
