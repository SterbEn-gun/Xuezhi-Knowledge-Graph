"""Run the integrated UI and the team's API on one loopback port."""
import argparse
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time
import webbrowser
from http.client import HTTPConnection

from alembic import command
from alembic.config import Config
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "apps" / "api"
WEB = ROOT / "apps" / "web" / "dist"
sys.path.insert(0, str(API))


def configure(data):
    data.mkdir(parents=True, exist_ok=True)
    key = data / "session.key"
    if not key.exists():
        with key.open("x", encoding="ascii") as target:
            target.write(secrets.token_urlsafe(48))
    os.environ.update(
        DATABASE_URL="sqlite:///" + (data / "learning.sqlite3").as_posix(),
        JWT_SECRET=key.read_text(encoding="ascii").strip(),
        STORAGE_ROOT=str(data / "uploads"),
        MAX_UPLOAD_MB="20",
        LOCAL_INTEGRATION="true", DEMO_MODE="false",
        LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false",
    )
    command.upgrade(Config(str(API / "alembic.ini")), "head")


def running(port):
    connection = HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        connection.request("GET", "/local/ready")
        response = connection.getresponse()
        return response.status == 200 and response.read(128) == b'"xuezhi-local"'
    except OSError:
        return False
    finally:
        connection.close()


def open_when_ready(port):
    for _ in range(90):
        if running(port):
            webbrowser.open(f"http://127.0.0.1:{port}/")
            return
        time.sleep(0.4)


def serve(data, port, promote=None, launch=False):
    if launch and not promote and running(port):
        open_when_ready(port)
        return
    configure(data)
    if promote:
        import runpy
        sys.argv = ["app.manage", "promote-teacher", promote]
        runpy.run_module("app.manage", run_name="__main__")
        return
    if not (WEB / "index.html").is_file():
        raise SystemExit("Missing web build. Run pnpm build:local in apps/web first.")
    from app.main import app
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    @app.get("/local/ready", include_in_schema=False)
    def ready():
        return "xuezhi-local"

    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    if launch:
        threading.Thread(target=open_when_ready, args=(port,), daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="isolated temporary data on port 5175")
    parser.add_argument("--promote-teacher", metavar="REGISTERED_EMAIL")
    parser.add_argument("--open", action="store_true", help="open or reuse the local service")
    args = parser.parse_args()
    if args.test:
        with tempfile.TemporaryDirectory(prefix="xuezhi-e2e-") as tmp:
            serve(Path(tmp), 5175)
    else:
        serve(ROOT / "data" / "local-integration", 5174, args.promote_teacher, args.open)
