"""API key resolution. Anvil-runtime-safe (no annotations)."""

import os

import anvil
import anvil.secrets

_SECRET_NAME = "MAIVN_API_KEY"
_configured_key = None
_SHOWCASE_APP_ID = "5FNYHSXKRXM44N4P"
# Set on the server process by whoever runs a local copy of the showcase (Anvil App
# Server). Apps hosted on anvil.works cannot set process environment variables, so a
# consuming app can never switch this on and borrow a key.
_LOCAL_SHOWCASE_FLAG = "MAIVN_ANVIL_LOCAL_SHOWCASE"


def is_showcase():
    """True in the published showcase app, or a local copy its operator marked as one."""
    if getattr(getattr(anvil, "app", None), "id", None) == _SHOWCASE_APP_ID:
        return True
    return os.environ.get(_LOCAL_SHOWCASE_FLAG) == "1"


class MaivnConfigError(RuntimeError):
    """Raised when required connector configuration is missing."""


def configure(*, api_key):
    """Set the host application's key from its own server module and App Secret."""
    global _configured_key
    if not isinstance(api_key, str) or not api_key.strip():
        raise MaivnConfigError("The mAIvn API key must be a non-empty string.")
    _configured_key = api_key


def resolve_api_key(explicit=None):
    """Resolve an explicit/host key; only the showcase reads its own secret."""
    if explicit is None:
        explicit = _configured_key
    if explicit is None:
        # App Secrets in a dependency can resolve to the dependency's values.
        # Never silently lend the showcase key to a consuming application.
        if not is_showcase():
            raise MaivnConfigError(
                "Call config.configure(api_key=anvil.secrets.get_secret('MAIVN_API_KEY')) "
                "in your host app's server module, or pass api_key explicitly."
            )
        try:
            explicit = anvil.secrets.get_secret(_SECRET_NAME)
        except Exception:  # noqa: BLE001 - secret-store failures are configuration errors
            explicit = None
        if explicit is None and os.environ.get(_LOCAL_SHOWCASE_FLAG) == "1":
            # A local App Server has no App Secrets unless passed on its command line,
            # where other processes could read it; the launcher sets the environment.
            explicit = os.environ.get(_SECRET_NAME)
        if explicit is None:
            raise MaivnConfigError(
                f"Set the '{_SECRET_NAME}' App Secret (Anvil -> Secrets) "
                "or pass api_key explicitly."
            ) from None
    if not isinstance(explicit, str) or not explicit.strip():
        raise MaivnConfigError("The mAIvn API key must be a non-empty string.")
    return explicit
