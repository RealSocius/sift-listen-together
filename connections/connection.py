"""What both ways to connect can do."""
from abc import ABC, abstractmethod


class ConnectionFailed(Exception):
    """With a text for the user."""


class HostConnection(ABC):
    invite_code: str
    problem = None

    @abstractmethod
    def publish(self, song):
        """Returns how many guests there are, or None if nobody can know."""

    @abstractmethod
    def close(self):
        """Tells the guests that the session is over."""


class GuestConnection(ABC):
    is_connected = False
    end_reason = None
    problem = None

    @abstractmethod
    def listen(self):
        """Runs until the session ends, and connects again if the connection breaks."""

    @abstractmethod
    def current_song(self):
        """The host's song with its position by now."""

    def close(self):
        pass
