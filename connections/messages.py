"""What host and guests tell each other. Newer versions may add fields and kinds, so unknown ones are fine."""
import base64
import json
import math
from dataclasses import asdict, dataclass
from typing import Optional

from connections.encryption import seal, unseal
from connections.keys import is_public_key, is_signed_by, sign
from music.song import Song

HOST, GUEST = "host", "guest"
STATE, END, REPORT, LEAVE = "state", "end", "report", "leave"
PLAYING, SEARCHING, NOT_FOUND, PROBLEM = "playing", "searching", "not found", "problem"
STATES = (PLAYING, SEARCHING, NOT_FOUND, PROBLEM)
# Hides how long the title is. ntfy takes up to 4096 bytes after the encryption.
PADDED_BYTES = 1024
MAXIMUM_BYTES = 2900
MAXIMUM_NAME_LENGTH = 30
MAXIMUM_NOTICE_LENGTH = 600
MAXIMUM_APART_SECONDS = 9999


class MessageTooLong(Exception):
    pass


@dataclass(frozen=True)
class HostState:
    song: Optional[Song]
    # Counts the songs of a session, so that a report clearly belongs to one of them.
    song_number: int
    notice: Optional[str] = None

    def to_message(self):
        return {"song": asdict(self.song) if self.song else None, "song_number": self.song_number, "notice": self.notice}

    @classmethod
    def from_message(cls, message):
        """Raises an error if anything in it isn't as expected."""
        notice = message.get("notice")
        return cls(
            song=Song.from_host(message["song"]) if message["song"] else None,
            song_number=int(message["song_number"]),
            notice=clean_text(notice, MAXIMUM_NOTICE_LENGTH) if notice else None,
        )


@dataclass(frozen=True)
class Report:
    """How a guest is doing. Everybody with the invite can claim anything here."""
    name: str
    service: str
    state: str
    song_number: int
    apart: Optional[float] = None

    def to_message(self):
        return asdict(self)

    @classmethod
    def from_message(cls, message):
        apart = message.get("apart")
        return cls(
            name=clean_text(message["name"], MAXIMUM_NAME_LENGTH) or "Guest",
            service=clean_text(message["service"], MAXIMUM_NAME_LENGTH),
            # An unknown one must not look like a song that wasn't found.
            state=message["state"] if message["state"] in STATES else SEARCHING,
            song_number=int(message["song_number"]),
            apart=_apart(apart) if apart is not None else None,
        )


def seal_host_message(room, message):
    context = _context(room.invite, HOST)
    return seal(room.invite.key, _sign(room.private_key, _encode(message), context), context)


def open_host_message(invite, sealed):
    """Raises a ValueError unless it comes from the host."""
    context = _context(invite, HOST)
    signature, content = _split(unseal(invite.key, sealed, context))
    _check_signature(invite.public_key, signature, content, context)
    return json.loads(content)


def seal_guest_message(invite, identity, message):
    context = _context(invite, GUEST)
    content = _encode({**message, **identity.public_keys()})
    return seal(invite.key, _sign(identity.signing_key, content, context), context)


def open_guest_message(invite, sealed):
    """Raises a ValueError unless it comes from the member it names, who has the invite."""
    context = _context(invite, GUEST)
    signature, content = _split(unseal(invite.key, sealed, context))
    message = json.loads(content)
    _check_signature(base64.b64decode(message["member"], validate=True), signature, content, context)
    return message


def clean_text(text, maximum_length):
    """Without line breaks and invisible signs, which could disguise something in Sift."""
    if not isinstance(text, str):
        raise ValueError("Not a text")
    return "".join(filter(str.isprintable, text)).strip()[:maximum_length]


def _encode(message):
    content = json.dumps(message, ensure_ascii=False).encode().ljust(PADDED_BYTES)
    if len(content) > MAXIMUM_BYTES:
        raise MessageTooLong
    return content


def _sign(private_key, content, context):
    signature = sign(private_key, context + content)
    return bytes([len(signature)]) + signature + content


def _split(signed):
    content_start = 1 + signed[0]
    return signed[1:content_start], signed[content_start:]


def _check_signature(public_key, signature, content, context):
    if not is_public_key(public_key) or not is_signed_by(public_key, signature, context + content):
        raise ValueError("The signature is wrong")


def _context(invite, sender):
    return f"{sender}:{invite.topic}".encode()


def _apart(value):
    seconds = float(value)
    if not math.isfinite(seconds):
        raise ValueError("Not a time")
    return max(-MAXIMUM_APART_SECONDS, min(MAXIMUM_APART_SECONDS, seconds))
