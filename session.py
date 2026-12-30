"""What the pages in Sift and the helper in the background tell each other, as files in SIFT_DATA."""
import base64
import ipaddress
import json
import os
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

FOLDER = Path(os.environ["SIFT_DATA"]) / "session"
ACTIVE_FILE = FOLDER / "active"
STATUS_FILE = FOLDER / "status.json"
INVITE_FILE = FOLDER / "invite"
ERROR_LOG = FOLDER / "error.log"
# Playing a song can keep the helper busy for a while.
HELPER_TIMEOUT_SECONDS = 60
# Raise it when guests of older versions can't follow anymore.
PROTOCOL_VERSION = 2
# The first version had no number in its invites.
FIRST_INVITE_BYTES = 54
NOT_AN_INVITE = "That isn’t an invite. Copy it again"


class InvalidInvite(Exception):
    """With a text for the user."""


@dataclass(frozen=True)
class Invite:
    address: str
    port: int
    # Of the host's certificate, so that nobody else can pose as the host.
    fingerprint: bytes
    token: bytes

    def encode(self):
        content = bytes([PROTOCOL_VERSION]) + ipaddress.IPv4Address(self.address).packed + self.port.to_bytes(2, "big") + self.fingerprint + self.token
        return base64.urlsafe_b64encode(content).decode()

    @classmethod
    def decode(cls, code):
        try:
            content = base64.b64decode(code.strip(), altchars=b"-_", validate=True)
        except ValueError as error:
            raise InvalidInvite(NOT_AN_INVITE) from error
        if len(content) < FIRST_INVITE_BYTES:
            raise InvalidInvite(NOT_AN_INVITE)
        if len(content) == FIRST_INVITE_BYTES or content[0] < PROTOCOL_VERSION:
            raise InvalidInvite("The host has an older version of Listen Together and needs to update it")
        if content[0] > PROTOCOL_VERSION:
            raise InvalidInvite("The host has a newer version of Listen Together. Update yours")
        address = ipaddress.IPv4Address(content[1:5])
        if len(content) != FIRST_INVITE_BYTES + 1 or not address.is_private:
            raise InvalidInvite(NOT_AN_INVITE)
        return cls(str(address), int.from_bytes(content[5:7], "big"), content[7:39], content[39:])


def start_helper(script, service, invite_code=""):
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    session_id = uuid.uuid4().hex
    write_file(STATUS_FILE, json.dumps({"role": Path(script).stem}))
    write_file(INVITE_FILE, invite_code)
    write_file(ACTIVE_FILE, session_id)
    with open(ERROR_LOG, "w") as error_log:
        subprocess.Popen(
            [sys.executable, "-B", script, session_id, service], cwd=Path(__file__).parent, start_new_session=True,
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
        return {"ended": status.get("ended")}
    if age > HELPER_TIMEOUT_SECONDS:
        return {"ended": "The session stopped unexpectedly"}
    return status


def write_status(session_id, status):
    if is_active(session_id):
        write_file(STATUS_FILE, json.dumps(status))


def end(session_id, reason):
    if is_active(session_id):
        write_file(STATUS_FILE, json.dumps({"ended": reason}))
        stop()


def write_file(path, content):
    temporary = path.with_name(f"{path.name}.{os.getpid()}")
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
        file.write(content)
    os.replace(temporary, path)
