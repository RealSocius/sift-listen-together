"""What the pages in Sift and the helper in the background tell each other, as files in SIFT_DATA."""
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

FOLDER = Path(os.environ["SIFT_DATA"]) / "session"
ACTIVE_FILE = FOLDER / "active"
STATUS_FILE = FOLDER / "status.json"
INVITE_FILE = FOLDER / "invite"
ERROR_LOG = FOLDER / "error.log"
# Playing a song can keep the helper busy for a while.
HELPER_TIMEOUT_SECONDS = 60


def start_helper(script, service, invite_code="", options=()):
    session_id = uuid.uuid4().hex
    write_file(STATUS_FILE, json.dumps({"role": Path(script).stem, "service": service}))
    write_file(INVITE_FILE, invite_code)
    write_file(ACTIVE_FILE, session_id)
    with open(ERROR_LOG, "w") as error_log:
        subprocess.Popen(
            [sys.executable, "-B", script, session_id, service, *options], cwd=Path(__file__).parent, start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=error_log,
        )


def stop():
    ACTIVE_FILE.unlink(missing_ok=True)


def is_active(session_id):
    try:
        return ACTIVE_FILE.read_text() == session_id
    except FileNotFoundError:
        return False


def read_status():
    """Of the running session, or of the last one if it has ended by itself."""
    try:
        status = json.loads(STATUS_FILE.read_text())
        age = time.time() - STATUS_FILE.stat().st_mtime
    except FileNotFoundError:
        return {}
    if not ACTIVE_FILE.exists():
        return {"ended": status.get("ended"), "last_role": status.get("last_role")}
    if age > HELPER_TIMEOUT_SECONDS:
        return {"ended": "The session stopped unexpectedly"}
    return status


def write_status(session_id, status):
    if is_active(session_id):
        write_file(STATUS_FILE, json.dumps(status))


def end(session_id, role, reason):
    if is_active(session_id):
        write_file(STATUS_FILE, json.dumps({"ended": reason, "last_role": role}))
        stop()


def write_file(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
        file.write(content)
    os.replace(temporary, path)
