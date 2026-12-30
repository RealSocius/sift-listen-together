"""Goes to the next song if no guest can hear the current one."""
import time

from connections.messages import NOT_FOUND, PLAYING

MAXIMUM_SKIPS_IN_A_ROW = 5
NOTICE_SECONDS = 20


class Skipper:
    def __init__(self, player):
        self._player = player
        self._skipped_number = None
        self._skips_in_a_row = 0
        self._notice = None
        self._noticed_at = float("-inf")
        self.problem = None

    @property
    def notice(self):
        return self._notice if time.monotonic() - self._noticed_at < NOTICE_SECONDS else None

    def update(self, song, song_number, reports, is_enabled):
        is_heard = any(report.state == PLAYING and report.song_number == song_number for report in reports)
        if is_heard or not is_enabled:
            self._skips_in_a_row = 0
            self.problem = None
            return
        if not song or not song.playing or song_number == self._skipped_number or not _is_missing(song_number, reports):
            return
        if self._skips_in_a_row >= MAXIMUM_SKIPS_IN_A_ROW:
            self.problem = f"{MAXIMUM_SKIPS_IN_A_ROW} songs in a row were skipped, so this one plays on although no guest has it"
            return
        self._player.play_next()
        self._skipped_number = song_number
        self._skips_in_a_row += 1
        services = " or ".join(sorted({report.service for report in reports}))
        self._notice = f"Skipped: {song.title} wasn’t found in {services}"
        self._noticed_at = time.monotonic()


def _is_missing(song_number, reports):
    """Only if every guest has said so about this very song."""
    return bool(reports) and all(report.state == NOT_FOUND and report.song_number == song_number for report in reports)
