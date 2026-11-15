import os
import asyncio
import sys
os.environ["DATABASE_URL"] = "sqlite://"
# TestClient's AnyIO blocking portal hangs in this Windows host's Proactor
# self-pipe creation. Selector is scoped to the test process, not production.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
