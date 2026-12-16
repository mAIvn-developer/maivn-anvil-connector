# This repository is an Anvil dependency app. Learn more at https://anvil.works/
# Server-side execution is owned by the Anvil App Server runtime.

from __future__ import annotations

import os

__path__ = [
    os.path.join(os.path.dirname(__file__), "server_code"),
    os.path.join(os.path.dirname(__file__), "client_code"),
]
