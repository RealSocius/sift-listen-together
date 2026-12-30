"""What the user has set."""
import json
import os
from pathlib import Path

import session
from connections.invites import is_server_address
from connections.messages import MAXIMUM_NAME_LENGTH, clean_text

FILE = Path(os.environ["SIFT_DATA"]) / "settings.json"
DEFAULTS = {"server": "", "name": "", "skips_missing_songs": True}


class InvalidAddress(Exception):
    pass


def read():
    try:
        return {**DEFAULTS, **json.loads(FILE.read_text())}
    except FileNotFoundError:
        return DEFAULTS


def save_server(address):
    server = address.strip().rstrip("/").lower()
    if server and not is_server_address(server):
        raise InvalidAddress
    _save(server=server)


def save_name(name):
    _save(name=clean_text(name, MAXIMUM_NAME_LENGTH))


def switch_skipping():
    _save(skips_missing_songs=not read()["skips_missing_songs"])


def _save(**changes):
    session.write_file(FILE, json.dumps({**read(), **changes}))
