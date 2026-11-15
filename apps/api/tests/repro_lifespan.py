import faulthandler
import sys
import asyncio
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

faulthandler.enable()
faulthandler.dump_traceback_later(10, repeat=True, file=sys.stderr)

from fastapi.testclient import TestClient
from app.main import app

print("before TestClient enter", flush=True)
with TestClient(app):
    print("TestClient entered", flush=True)
print("TestClient exited", flush=True)
