"""What every music app on this Mac can do in a session."""
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path


class PlayerError(Exception):
    pass


class SongNotFound(PlayerError):
    pass


class Player(ABC):
    service: str
    app_identifier: str

    def missing_requirement(self):
        return None

    @abstractmethod
    def read_song(self):
        """Returns None if nothing is playing that can be shared."""

    @abstractmethod
    def load(self, song):
        """Finds the host's song in this app and plays it, or raises SongNotFound."""

    @abstractmethod
    def play(self):
        pass

    @abstractmethod
    def pause(self):
        pass

    @abstractmethod
    def seek(self, position):
        pass

    @abstractmethod
    def play_next(self):
        pass


def run(command, standard_input=""):
    try:
        result = subprocess.run(command, input=standard_input, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise PlayerError(f"{Path(command[0]).name} didn’t answer") from error
    if result.returncode != 0:
        raise PlayerError(f"{Path(command[0]).name} failed")
    return result.stdout
