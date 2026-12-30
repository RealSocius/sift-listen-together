"""What the host tells the guests about a song."""
import math
import re
from dataclasses import dataclass
from typing import Optional

SPOTIFY_ID = re.compile(r"[A-Za-z0-9]{22}")
SAME_LENGTH_SECONDS = 3
MAXIMUM_TEXT_LENGTH = 500
# Such as “ (feat. …)”, “ [Live]” or “ - Remastered 2011”.
TITLE_ADDITION = re.compile(r"\s+[(\[]|\s+-\s+")


@dataclass(frozen=True)
class Song:
    title: str
    artist: str
    album: str
    duration: float
    position: float
    playing: bool
    # macOS doesn't tell the ids of YouTube Music.
    spotify_id: Optional[str] = None

    @classmethod
    def from_host(cls, message):
        """Raises an error if anything in it isn't as expected."""
        return cls(
            title=_text(message["title"]),
            artist=_text(message["artist"]),
            album=_text(message["album"]),
            duration=_seconds(message["duration"]),
            position=_seconds(message["position"]),
            playing=message["playing"] is True,
            spotify_id=_spotify_id(message["spotify_id"]),
        )

    @property
    def plain_title(self):
        return plain_title(self.title)

    def has_length_of(self, seconds):
        return abs(self.duration - seconds) <= SAME_LENGTH_SECONDS

    def is_same_as(self, other):
        return (
            (self.title, self.artist, self.spotify_id) == (other.title, other.artist, other.spotify_id)
            and self.has_length_of(other.duration)
        )


def plain_title(title):
    """Without additions, which differ between services."""
    return TITLE_ADDITION.split(title)[0].strip()


def _text(value):
    if not isinstance(value, str) or len(value) > MAXIMUM_TEXT_LENGTH:
        raise ValueError("Not a text")
    return value


def _seconds(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("Not a time")
    return seconds


def _spotify_id(value):
    if value is not None and not SPOTIFY_ID.fullmatch(value):
        raise ValueError("Not a Spotify id")
    return value
