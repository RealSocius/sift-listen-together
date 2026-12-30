"""Tests the way to a server step by step, without anything from a session."""
import json
import platform
import secrets
import subprocess
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from connections import curl
from connections.invites import PROTOCOL_VERSION

LOOKUP_TIMEOUT_SECONDS = 10
FAMILIES = {"ip_address": ("IPv4", "-4"), "ipv6_address": ("IPv6", "-6")}


@dataclass(frozen=True)
class Step:
    name: str
    is_fine: bool
    detail: str


def check_server(server_address):
    """Stops at the first step that fails, because the later ones need it."""
    steps = []
    for find_out in (_look_up, _connect, _ask_health, _use_topic):
        steps += find_out(server_address)
        if not steps[-1].is_fine:
            break
    return steps


def report(server_address, steps):
    lines = [
        f"Listen Together, connection check, {time.strftime('%Y-%m-%d %H:%M %Z')}",
        f"Server: {server_address}",
        f"macOS {platform.mac_ver()[0]}, protocol {PROTOCOL_VERSION}",
        *(f"{'OK    ' if step.is_fine else 'FAILED'} {step.name}: {step.detail}" for step in steps),
    ]
    return "\n".join(lines)


def _look_up(server_address):
    addresses = _addresses(server_address)
    if not addresses:
        return [Step("Name", False, curl.PROBLEMS[curl.NOT_FOUND])]
    return [Step("Name", True, ", ".join(address for _, address in addresses))]


def _addresses(server_address):
    """As macOS knows them, which can differ from what a name server answers."""
    try:
        answer = subprocess.run(
            ["/usr/bin/dscacheutil", "-q", "host", "-a", "name", urlsplit(server_address).hostname],
            capture_output=True, text=True, timeout=LOOKUP_TIMEOUT_SECONDS,
        ).stdout
    except subprocess.TimeoutExpired:
        return []
    entries = [line.split(": ", 1) for line in answer.splitlines() if ": " in line]
    return [(kind, address) for kind, addresses in entries if kind in FAMILIES for address in addresses.split()]


def _connect(server_address):
    """One way is enough, but the report should tell if the other one is broken."""
    kinds = dict.fromkeys(kind for kind, _ in _addresses(server_address))
    answers = {name: curl.request(f"{server_address}/v1/health", option) for name, option in map(FAMILIES.get, kinds)}
    details = ", ".join(f"{name} {'works' if answer.exit_code == 0 else f'fails (curl {answer.exit_code})'}" for name, answer in answers.items())
    if any(answer.exit_code == 0 for answer in answers.values()):
        return [Step("Encrypted connection", True, details)]
    return [Step("Encrypted connection", False, f"{curl.request(server_address).problem} ({details})")]


def _ask_health(server_address):
    answer = curl.request(f"{server_address}/v1/health")
    if answer.problem:
        return [Step("Server", False, answer.problem)]
    try:
        is_healthy = json.loads(answer.body)["healthy"] is True
    except (ValueError, KeyError, TypeError):
        return [Step("Server", False, "Something else than an ntfy server answered. The network may ask for a login")]
    return [Step("Server", is_healthy, "Healthy" if is_healthy else "The server says that it isn’t healthy. Try again later")]


def _use_topic(server_address):
    topic_url = f"{server_address}/listen-{secrets.token_hex(16)}"
    content = secrets.token_hex(16)
    started_at = time.monotonic()
    written = curl.request(topic_url, content=content)
    if written.problem:
        return [Step("Sending", False, written.problem)]
    sending = Step("Sending", True, f"{time.monotonic() - started_at:.1f} s")
    read = curl.request(f"{topic_url}/json?poll=1&since=1m")
    if read.problem or content not in read.body:
        return [sending, Step("Receiving", False, read.problem or "The message didn’t come back. The server has to keep messages for 10 minutes")]
    return [sending, Step("Receiving", True, "The message came back")]
