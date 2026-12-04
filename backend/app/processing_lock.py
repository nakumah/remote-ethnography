import hashlib
import os
from contextlib import contextmanager
from functools import wraps

from fastapi import HTTPException
from filelock import FileLock, Timeout

from . import database


@contextmanager
def _lock(kind: str, identifier: str):
    """Acquire a nonblocking file lock or report a conflicting operation."""
    directory = database.data_directory() / "processing-locks"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "posix":
        os.chmod(directory, 0o700)
    digest = hashlib.sha256(identifier.encode("utf-8")).hexdigest()
    lock = FileLock(str(directory / f"{kind}-{digest}.lock"), fallback_to_soft=False, preserve_lock_file=True)
    try:
        with lock.acquire(timeout=0):
            yield
    except Timeout as exc:
        raise HTTPException(409, "The participant or provider is busy. Please retry when processing finishes.") from exc


def participant_guard(function):
    """Serialize a synchronous operation against the participant's other work."""
    @wraps(function)
    def guarded(participant_id, *args, **kwargs):
        """Call the wrapped operation while holding its participant lock."""
        with _lock("participant", participant_id):
            return function(participant_id, *args, **kwargs)
    return guarded


def provider_guard(provider: str):
    """Build a decorator locking a provider and participant during processing."""
    def decorator(function):
        """Wrap the provider operation with the required locks."""
        @wraps(function)
        def guarded(participant_id, *args, **kwargs):
            """Call the operation with provider and participant locks held."""
            with _lock("provider", provider), _lock("participant", participant_id):
                return function(participant_id, *args, **kwargs)
        return guarded
    return decorator


def provider_settings_guard(function):
    """Serialize a provider-settings change with provider processing."""
    @wraps(function)
    def guarded(provider, *args, **kwargs):
        """Call the settings operation while holding the provider lock."""
        with _lock("provider", provider):
            return function(provider, *args, **kwargs)
    return guarded


def workspace_provider_guard(function):
    """Serialize a workspace-wide operation against both provider types."""
    @wraps(function)
    def guarded(*args, **kwargs):
        """Call the operation while holding both provider locks."""
        with _lock("provider", "deepl"), _lock("provider", "openai"):
            return function(*args, **kwargs)
    return guarded
