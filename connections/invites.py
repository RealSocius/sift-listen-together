"""The text that a host sends to the guests."""
import base64
import ipaddress
import re
from dataclasses import dataclass

# Raise it when guests of older versions can't follow anymore.
PROTOCOL_VERSION = 3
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
        if len(content) != 6 + FINGERPRINT_BYTES + TOKEN_BYTES or not address.is_private:
            raise InvalidInvite(NOT_AN_INVITE)
        token_start = 6 + FINGERPRINT_BYTES
        return cls(str(address), int.from_bytes(content[4:6], "big"), content[6:token_start], content[token_start:])


@dataclass(frozen=True)
class ServerInvite:
    server_address: str
    # Only in the invite, so that the server can neither read nor forge messages.
    key: bytes
    topic_id: bytes

    @property
    def topic(self):
        return f"listen-{self.topic_id.hex()}"

    def encode(self):
        return _encode(SERVER, self.key + self.topic_id + self.server_address.encode("ascii"))

    @classmethod
    def from_content(cls, content):
        address_start = KEY_BYTES + TOPIC_BYTES
        address = content[address_start:].decode("ascii", "replace")
        if not is_server_address(address):
            raise InvalidInvite(NOT_AN_INVITE)
        return cls(address, content[:KEY_BYTES], content[KEY_BYTES:address_start])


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
