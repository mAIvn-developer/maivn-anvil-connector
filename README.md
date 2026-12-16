# mAIvn for Anvil

Add a streaming chat panel to an Anvil form, ask users for approval during a run, or use a run panel for structured results. The example chats are simulations. A connected agent or the live documentation assistant can incur usage charges.

## Connect your first agent

1. On the Anvil Start Page choose **Clone from GitHub** and enter `https://github.com/mAIvn-developer/maivn-anvil-connector.git`. Check that the copy contains `server_code/gateway.py` and `client_code/guide.py`. If either is missing, use a matching release or a dependency token from the publisher.
2. In the app that will use the connector, select the copy under **Settings → Dependencies → My Apps**. For a token, use **Third Party** instead. Anvil imports the dependency as `maivn_anvil_connector`. Installing the connector wheel alone only supplies package metadata.
3. In that same app, use Python 3.11 or newer on the server (Python 3.12 for the hosted showcase), install `maivn==3.3.0`, and enable background tasks. Check your plan’s task time limit. Enable Users, Secrets and Data Tables.
4. Store your key in the app secret `MAIVN_API_KEY`. Add a Boolean column named `can_use_agents` to Users. Only a trusted server or administrator should enable that flag. Use your own sign-in flow.
5. Create both tables below with **no client access** and **full server access**. The complete schema is in [anvil.yaml](anvil.yaml).

| Table | Text columns | Other columns |
| --- | --- | --- |
| `maivn_events` | `session_id`, `kind` | `seq` (number), `payload` (simple object), `created` (date/time) |
| `maivn_io` | `session_id`, `interrupt_id`, `prompt`, `input_type`, `response`, `status` | `choices` (simple object), `is_private` (Boolean) |

### Server Module

Run this when the server module loads. Keep the key on the server. Supply an authorization callback for every agent or swarm reachable from the browser.

```python
import anvil.secrets
import anvil.users
from maivn_anvil_connector import config, gateway

config.configure(api_key=anvil.secrets.get_secret("MAIVN_API_KEY"))


def can_use_agents():
    user = anvil.users.get_user()
    return user is not None and user["can_use_agents"] is True


support = gateway.create_agent(
    "support",
    system_prompt="Help the user clearly and concisely.",
    authorize=can_use_agents,
    max_expense_usd="0.50",
)
```

The example limits each run to $0.50. Choose a limit that covers the model’s reservation and fits your budget. If the reservation exceeds the limit, the request can fail before the first response.

### Form

Add this inside the form’s `__init__` after `self.init_components(**properties)`.

```python
from maivn_anvil_connector.components.MaivnChatPanel import MaivnChatPanel

self.chat = MaivnChatPanel(agent_key="support")
self.add_component(self.chat)
```

Check `MaivnClient().status()["issues"]` from `maivn_anvil_connector.client` before sending a message. An empty list means the setup checks passed. It does not validate the key with a paid call. Sign in as an authorized user and send a short prompt to test live streaming. The panel includes Stop. A separate button can call `self.chat.cancel()`.

## Local Anvil App Server

Put the connector in a directory named **`maivn_anvil_connector`** beside the consuming app. The default hyphenated GitHub directory name fails the App Server’s Python package check. Use the dependency ID from your consuming app’s `anvil.yaml`. From the parent directory, with the SDK installed in the App Server environment, run

```sh
anvil-app-server --app my_app --dep-id YOUR_DEPENDENCY_APP_ID=maivn_anvil_connector
```

Replace `my_app` and `YOUR_DEPENDENCY_APP_ID` with your own values. For a persistent mapping, see the [configuration example](local/anvil-server.config.yaml.example) and [Anvil App Server dependencies](https://github.com/anvil-works/anvil-runtime/blob/master/doc/dependencies.md). Use a separate data directory for local testing.

## Check a standalone checkout

With [uv](https://docs.astral.sh/uv/) and Python 3.12 available, run the tests from the connector directory. The `--no-sources` option requires the pinned SDK on your package index. In a platform checkout, run `uv run --locked pytest` to use the sibling SDK instead.

```sh
uv venv --python 3.12
uv pip install --no-sources --group dev . maivn==3.3.0
uv run --no-sync --no-env-file python -m pytest -q
```
