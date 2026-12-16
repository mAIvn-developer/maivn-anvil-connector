"""Server-only SDK factories and explicitly authorized browser actions."""

import importlib.metadata
import importlib.util
import re
import sys
from datetime import date, datetime

import anvil
import anvil.server
from anvil.tables import app_tables

from . import config, registry
from .server_context import on_anvil_server  # noqa: F401 - public tool decorator
from .version import __version__

_actions = {}
_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]*$")


def get_client(api_key=None, **options):
    """Create an SDK client; the caller owns its lifetime."""
    import maivn

    return maivn.Client(api_key=config.resolve_api_key(api_key), **options)


def create_agent(key, *, authorize=None, interrupt_mode="remote", max_expense_usd=None, **options):
    import maivn

    options.setdefault("name", key)
    if options.get("client") is None:
        options["api_key"] = config.resolve_api_key(options.get("api_key"))
    agent = maivn.Agent(**options)
    _register_scope(key, agent, authorize, interrupt_mode, max_expense_usd)
    return agent


def create_swarm(
    key, agents, *, authorize=None, interrupt_mode="remote", max_expense_usd=None, **options
):
    import maivn

    options.setdefault("name", key)
    swarm = maivn.Swarm(agents=agents, **options)
    _register_scope(key, swarm, authorize, interrupt_mode, max_expense_usd)
    return swarm


def _register_scope(key, scope, authorize, interrupt_mode, max_expense_usd=None):
    client = getattr(scope, "client", None)
    registry.register_agent(
        key,
        scope,
        authorize=authorize,
        interrupt_mode=interrupt_mode,
        interrupt_client=client,
        cancel=getattr(client, "cancel", None),
        max_expense_usd=max_expense_usd,
    )


def register_action(name, handler, *, authorize):
    """Allow a browser action only with an explicit authorization callback."""
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise ValueError("Action name must be a non-empty safe identifier")
    if not callable(handler) or not callable(authorize):
        raise TypeError("Action handler and authorize must be callable")
    _actions[name] = (handler, authorize)


def _portable(value):
    if value is None or isinstance(value, (str, bool, int, float, date, datetime)):
        return value
    media_type = getattr(anvil, "Media", None)
    if media_type is not None and isinstance(value, media_type):
        return value
    if isinstance(value, list):
        return [_portable(item) for item in value]
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise TypeError("Action result keys must be strings")
        return {key: _portable(item) for key, item in value.items()}
    dump = getattr(value, "model_dump", None)
    if callable(dump):
        return _portable(dump(mode="json"))
    raise TypeError("Action result is not portable")


@anvil.server.callable("maivn_call_action")
def call_action(action, **params):
    try:
        entry = _actions.get(action) if isinstance(action, str) else None
        if entry is None or entry[1](**params) is not True:
            raise PermissionError("Action unavailable")
    except Exception:
        raise PermissionError("Action unavailable") from None
    try:
        return _portable(entry[0](**params))
    except Exception:
        raise RuntimeError("Action failed") from None


@anvil.server.callable("maivn_connector_status")
def connector_status():
    """Report local setup only, without exposing secrets or contacting services."""
    try:
        version = importlib.metadata.version("maivn-anvil-connector")
    except importlib.metadata.PackageNotFoundError:
        version = __version__
    try:
        sdk_available = importlib.util.find_spec("maivn") is not None
    except (ImportError, ValueError):
        sdk_available = False
    try:
        sdk_version = importlib.metadata.version("maivn")
        release = tuple(int(part) for part in sdk_version.split(".")[:2])
        sdk_supported = (3, 3) <= release < (4, 0)
    except (importlib.metadata.PackageNotFoundError, ValueError):
        sdk_version, sdk_supported = None, False
    try:
        config.resolve_api_key()
        key_configured = True
    except config.MaivnConfigError:
        key_configured = False
    python_supported = sys.version_info >= (3, 11)
    missing_tables = []
    for table_name in ("maivn_events", "maivn_io"):
        try:
            getattr(app_tables, table_name)
        except AttributeError:
            missing_tables.append(table_name)
    issues = []
    if not python_supported:
        issues.append("Python 3.11 or newer is required by the SDK.")
    if not sdk_available:
        issues.append("Install the mAIvn SDK in the server environment.")
    elif not sdk_supported:
        issues.append("Install maivn>=3.3.0,<4 in the server environment.")
    if not key_configured:
        issues.append("Set MAIVN_API_KEY; host apps must also call config.configure().")
    if missing_tables:
        issues.append("Create host Data Tables: " + ", ".join(missing_tables) + ".")
    return {
        "version": version,
        "python_supported": python_supported,
        "sdk_available": sdk_available,
        "sdk_version": sdk_version,
        "sdk_supported": sdk_supported,
        "key_configured": key_configured,
        "tables_ready": not missing_tables,
        "issues": issues,
    }
