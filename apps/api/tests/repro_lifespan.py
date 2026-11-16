import faulthandler
import sys
import asyncio
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

faulthandler.enable()
faulthandler.dump_traceback_later(10, repeat=True, file=sys.stderr)

from app.testing import LifespanAsyncClient as ApiClient
from app.main import app

print("before explicit lifespan client enter", flush=True)
with ApiClient(app):
    print("explicit lifespan client entered", flush=True)
print("explicit lifespan client exited", flush=True)
