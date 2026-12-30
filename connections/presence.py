"""Which guests are there, from what they report through a server."""
import time

MAXIMUM_GUESTS = 50
SECONDS_BETWEEN_REPORTS = 60
# All guests may share one internet address and with it the limit of the server.
SECONDS_BETWEEN_REPORTS_PER_GUEST = 10
MISSED_REPORTS = 2.5


def seconds_between_reports(guest_count):
    return max(SECONDS_BETWEEN_REPORTS, SECONDS_BETWEEN_REPORTS_PER_GUEST * guest_count)


class Presence:
    def __init__(self):
        # Guests who left stay in it, so that nobody can bring them back with an old message.
        self._guests = {}

    def update(self, member, sequence, report):
        """The report is None if the guest has left."""
        last_sequence, _, _ = self._guests.get(member, (0, None, 0))
        is_new = member not in self._guests
        if sequence <= last_sequence or is_new and len(self._guests) >= MAXIMUM_GUESTS:
            return
        self._guests[member] = (sequence, report, time.monotonic())

    def reports(self):
        present = [(report, seen_at) for _, report, seen_at in list(self._guests.values()) if report]
        patience = MISSED_REPORTS * seconds_between_reports(len(present))
        return [report for report, seen_at in present if time.monotonic() - seen_at < patience]
