"""What both ways to connect can do."""
from abc import ABC, abstractmethod


class ConnectionFailed(Exception):
    """With a text for the user."""


class HostConnection(ABC):
    invite_code: str
    problem = None

    @abstractmethod
    def publish(self, state):
        pass

    @abstractmethod
    def reports(self):
        """Returns one for each guest who is there."""

    @abstractmethod
    def close(self, is_invite_replaced):
        """Tells the guests that the session is over."""


class GuestConnection(ABC):
    is_connected = False
    # Whether there was a connection before.
    was_connected = False
    end_reason = None
    problem = None

    @abstractmethod
    def start(self):
        """Keeps connecting again in the background until the session ends."""

    @abstractmethod
    def current_state(self):
        """What the host plays, with the position by now, or None without a connection."""

    @abstractmethod
    def report(self, report):
        """Takes the newest report and sends it when there is a reason to."""

    def close(self):
        pass


def end_text(is_invite_replaced):
    return "The host made a new invite. Ask for it to join again" if is_invite_replaced else "The host ended the session"
