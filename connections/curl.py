"""Requests to an ntfy server with curl, which uses the name lookup and the certificates of macOS."""
import subprocess
from dataclasses import dataclass

COMMAND = ["/usr/bin/curl", "-q", "-sS", "--proto", "=https"]
TIMEOUT_SECONDS = 10
MAXIMUM_ANSWER_BYTES = 1_000_000
NO_STATUS = "000"

NOT_FOUND = 6
CUT_OFF = "The connection was cut off. Security software may block it. Try another network"
PROBLEMS = {
    NOT_FOUND: "The server’s address wasn’t found. Check it, or try another network",
    7: "The server refused the connection. It may be down. Try again later",
    28: "The server didn’t answer in time. A firewall may block it. Try another network",
    35: CUT_OFF,
    52: CUT_OFF,
    56: CUT_OFF,
    60: "The server’s certificate isn’t trusted. Something may read the connection. Ask who runs the network",
}


@dataclass(frozen=True)
class Answer:
    exit_code: int
    status: str
    body: str

    @property
    def problem(self):
        return explain(self.exit_code, self.status)


def request(url, *options, content=None):
    try:
        result = subprocess.run(
            [*COMMAND, "--max-time", str(TIMEOUT_SECONDS), "--max-filesize", str(MAXIMUM_ANSWER_BYTES), *options,
             "-w", "\n%{http_code}", "-K", "-"],
            input=configuration(url, content), capture_output=True, text=True, errors="replace", timeout=TIMEOUT_SECONDS + 5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return Answer(28, NO_STATUS, "")
    body, _, status = result.stdout.rpartition("\n")
    return Answer(result.returncode, status, body)


def configuration(url, content=None):
    """For the standard input, because other programs on this Mac could read arguments."""
    lines = [f'url = "{url}"'] + ([f'data = "{content}"'] if content is not None else [])
    return "\n".join(lines) + "\n"


def explain(exit_code, status):
    if exit_code != 0:
        return PROBLEMS.get(exit_code, f"The connection to the server failed (curl {exit_code}). Try again later")
    if status == "200":
        return None
    if is_refusal(status):
        return "This server doesn’t allow public topics. Its owner has to allow listen-*"
    if status == "429":
        return "The server gets too many requests from this network. It goes on by itself"
    if status.startswith("5"):
        return f"The server has a problem ({status}). Try again later"
    return f"This doesn’t look like an ntfy server ({status}). Check the address"


def is_refusal(status):
    return status in ("401", "403")
