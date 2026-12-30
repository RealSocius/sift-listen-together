"""Sessions through a server keep their invite, so that everybody can come back without a new one."""
import base64
import json
from dataclasses import dataclass, field

import session
from connections.invites import InvalidInvite, ServerInvite, decode_invite
from connections.keys import create_private_key, public_key_of

HOSTED_FILE = session.FOLDER / "hosted-room"
JOINED_FILE = session.FOLDER / "joined-room"


@dataclass(frozen=True)
class HostedRoom:
    invite: ServerInvite
    private_key: bytes = field(repr=False)

    @classmethod
    def create(cls, server_address):
        private_key = create_private_key()
        return cls(ServerInvite.create(server_address, public_key_of(private_key)), private_key)


def hosted_room(server_address):
    """The one on this server. Makes one if there is none."""
    room = _read_hosted()
    return room if room and room.invite.server_address == server_address else replace_hosted(server_address)


def replace_hosted(server_address):
    room = HostedRoom.create(server_address)
    session.write_file(HOSTED_FILE, json.dumps({
        "invite": room.invite.encode(), "private_key": base64.b64encode(room.private_key).decode(),
    }))
    return room


def is_replaced(room):
    return _read_hosted() != room


def joined_invite():
    try:
        return decode_invite(JOINED_FILE.read_text())
    except (FileNotFoundError, InvalidInvite):
        # A version that broke with older ones needs a new invite anyway.
        return None


def remember_joined(invite):
    session.write_file(JOINED_FILE, invite.encode())


def forget_joined():
    JOINED_FILE.unlink(missing_ok=True)


def _read_hosted():
    try:
        saved = json.loads(HOSTED_FILE.read_text())
        return HostedRoom(decode_invite(saved["invite"]), base64.b64decode(saved["private_key"]))
    except (FileNotFoundError, InvalidInvite):
        return None
