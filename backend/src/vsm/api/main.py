"""The API on its own, for working on the program. People use vsm.launch instead.

    uv run uvicorn vsm.api.main:app --port 8000

There is no access key here, so use it on your own computer only.
"""

import os
from pathlib import Path

from vsm.api.app import create_app
from vsm.persistence.store import Store, default_url

store = Store(default_url())
store.create_schema()
app = create_app(store)
