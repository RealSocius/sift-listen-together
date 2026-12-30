"""The text that a host sends to the guests."""
import base64
import ipaddress
import re
import secrets
from dataclasses import dataclass

from connections.keys import PUBLIC_KEY_BYTES, is_public_key

# Only for changes that older versions can't live with. New fields in messages and invites are none.
PROTOCOL_VERSION = 4
# The first version had no number in its invites.
FIRST_INVITE_BYTES = 54
DIRECT, SERVER = 0, 1
FINGERPRINT_BYTES = 32
TOKEN_BYTES = 16
KEY_BYTES = 64
TOPIC_BYTES = 16
MAXIMUM_ADDRESS_LENGTH = 200
SERVER_ADDRESS = re.compile(r"https://[a-z0-9.-]+(?::[0-9]{1,5})?")
NOT_AN_INVITE = "That isn’t an invite. Copy it again"


class InvalidInvite(Exception):
    """With a text for the user."""


@dataclass(frozen=True)
class DirectInvite:
    address: str
    port: int
    # Of the host's certificate, so that nobody else can pose as the host.
    fingerprint: bytes
    token: bytes

    def encode(self):
        address = ipaddress.IPv4Address(self.address).packed
        return _encode(DIRECT, address + self.port.to_bytes(2, "big") + self.fingerprint + self.token)

    @classmethod
    def from_content(cls, content):
        address = ipaddress.IPv4Address(content[:4])
        token_start = 6 + FINGERPRINT_BYTES
        token_end = token_start + TOKEN_BYTES
        if len(content) < token_end or not address.is_private:
            raise InvalidInvite(NOT_AN_INVITE)
        port = int.from_bytes(content[4:6], "big")
        return cls(str(address), port, content[6:token_start], content[token_start:token_end])


@dataclass(frozen=True)
class ServerInvite:
    server_address: str
    # Only in the invite, so that the server can't read messages.
    key: bytes
    topic_id: bytes
    # Only the host can sign for it, so that nobody else can control the guests.
    public_key: bytes

    @property
    def topic(self):
        return f"listen-{self.topic_id.hex()}"

    @property
    def topic_url(self):
        return f"{self.server_address}/{self.topic}"

    def encode(self):
        address = self.server_address.encode("ascii")
        return _encode(SERVER, self.key + self.topic_id + self.public_key + bytes([len(address)]) + address)

    @classmethod
    def create(cls, server_address, public_key):
        return cls(server_address, secrets.token_bytes(KEY_BYTES), secrets.token_bytes(TOPIC_BYTES), public_key)

    @classmethod
    def from_content(cls, content):
        topic_end = KEY_BYTES + TOPIC_BYTES
        address_start = topic_end + PUBLIC_KEY_BYTES
        if len(content) <= address_start:
            raise InvalidInvite(NOT_AN_INVITE)
        address_length, rest = content[address_start], content[address_start + 1:]
        address = rest[:address_length].decode("ascii", "replace")
        public_key = content[topic_end:address_start]
        if not is_server_address(address) or not is_public_key(public_key):
            raise InvalidInvite(NOT_AN_INVITE)
        return cls(address, content[:KEY_BYTES], content[KEY_BYTES:topic_end], public_key)


def is_server_address(address):
    return len(address) <= MAXIMUM_ADDRESS_LENGTH and SERVER_ADDRESS.fullmatch(address) is not None


def decode_invite(code):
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
    invite_type = {DIRECT: DirectInvite, SERVER: ServerInvite}.get(content[1])
    if not invite_type:
        raise InvalidInvite(NOT_AN_INVITE)
    return invite_type.from_content(content[2:])


def _encode(kind, content):
    return base64.urlsafe_b64encode(bytes([PROTOCOL_VERSION, kind]) + content).decode()
