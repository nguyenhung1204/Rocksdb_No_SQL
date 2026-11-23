"""Entry point for the local Flask demo."""

import atexit
import os

from webapp import create_app
from webapp.maintenance import start_auto_maintenance, start_retention_worker
from waitress import serve


app = create_app()
app.extensions["retention_worker"] = None
app.extensions["shutdown_complete"] = False


def server_options(environ=None):
    """Read bounded Waitress settings while keeping the default loopback-only."""
    env = os.environ if environ is None else environ
    host = env.get("LOGSTORE_HOST", "127.0.0.1").strip()
    if not host:
        raise ValueError("LOGSTORE_HOST không được để trống")
    try:
        port = int(env.get("LOGSTORE_PORT", "5000"))
        threads = int(env.get("LOGSTORE_THREADS", "8"))
    except (TypeError, ValueError) as error:
        raise ValueError("LOGSTORE_PORT và LOGSTORE_THREADS phải là số nguyên") from error
    if not 1 <= port <= 65535:
        raise ValueError("LOGSTORE_PORT phải trong khoảng 1-65535")
    if not 1 <= threads <= 64:
        raise ValueError("LOGSTORE_THREADS phải trong khoảng 1-64")
    return {"host": host, "port": port, "threads": threads}


def shutdown_application(application=app):
    """Stop maintenance before closing whichever store is active after restore."""
    if application.extensions.get("shutdown_complete"):
        return
    worker = application.extensions.pop("retention_worker", None)
    auto_worker = application.extensions.pop("auto_maintenance", None)
    try:
        if worker is not None:
            worker.stop()
        if auto_worker is not None:
            auto_worker.stop()
    finally:
        try:
            active_store = application.extensions.get("logstore")
            if active_store is not None:
                active_store.close()
        finally:
            application.extensions["shutdown_complete"] = True


def run_server(application=app, server=serve):
    options = server_options()
    application.extensions["retention_worker"] = start_retention_worker(application)
    application.extensions["auto_maintenance"] = start_auto_maintenance(application)
    try:
        server(application, **options)
    finally:
        shutdown_application(application)


atexit.register(shutdown_application)


if __name__ == "__main__":
    try:
        run_server()
    except ValueError as error:
        raise SystemExit(str(error)) from error
