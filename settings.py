"""The server for sessions, if the user has set one."""
import json
import os
from pathlib import Path

from connections.invites import is_server_address

FILE = Path(os.environ["SIFT_DATA"]) / "settings.json"


class InvalidAddress(Exception):
    pass


def read_server():
    try:
        return json.loads(FILE.read_text())["server"]
    except FileNotFoundError:
        return ""


def save_server(address):
    server = address.strip().rstrip("/").lower()
    if server and not is_server_address(server):
        raise InvalidAddress
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps({"server": server}))
