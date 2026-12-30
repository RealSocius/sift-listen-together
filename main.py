"""The pages in Sift. Sift adds the arguments of an action to those of the command."""
import json
import sys
import time

import session
import settings
from connections.invites import InvalidInvite, decode_invite
from music import players
from music.player import PlayerError

START_TIMEOUT_SECONDS = 15


def show():
    status = session.read_status()
    if status.get("role") == "host":
        return {"view": page(host_items(status))}
    if status.get("role") == "guest":
        return {"view": page(guest_items(status))}
    return {"view": page(idle_items(status.get("ended")))}


def start(service):
    session.start_helper("host.py", service)
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        status = session.read_status()
        if status.get("invite"):
            return {"copy": {"text": status["invite"]}, "message": {"text": "Invite copied", "style": "success"}}
        if status.get("ended"):
            return failure(status["ended"])
        time.sleep(0.1)
    session.stop()
    return failure("The session didn’t start")


def ask_invite(service):
    return {"view": {
        "type": "form",
        "title": "Join a Session",
        "fields": [{
            "id": "invite", "type": "text", "title": "Invite",
            "help": "From the person who picks the music. Their songs replace your queue.",
        }],
        "submit": {"title": "Join", "run": ["join", service]},
    }}


def join(service):
    code = json.load(sys.stdin)["values"].get("invite", "").strip()
    try:
        decode_invite(code)
    except InvalidInvite as error:
        return failure(str(error))
    session.start_helper("guest.py", service, code)
    return {}


def ask_server():
    return {"view": {
        "type": "form",
        "title": "Server",
        "fields": [{
            "id": "server", "type": "text", "title": "Address", "placeholder": "https://ntfy.example.com",
            "value": settings.read_server(),
            "help": "Of an ntfy server for the sessions you host. Empty means directly in the same Wi-Fi.",
        }],
        "submit": {"title": "Save", "run": ["save-server"]},
    }}


def save_server():
    try:
        settings.save_server(json.load(sys.stdin)["values"].get("server", ""))
    except settings.InvalidAddress:
        return failure("Enter an address like https://ntfy.example.com")
    return {}


def stop():
    session.stop()
    return {}


def page(items):
    return {"type": "list", "title": "Listen Together", "refresh": 1, "sections": [{"items": items}]}


def idle_items(ended):
    try:
        services = [player.service for player in players.possible_players()]
    except PlayerError as error:
        return [row("problem", "exclamationmark.triangle.fill", str(error))]
    items = [
        row(f"start {service}", "play.circle.fill", "Start a Session", f"You pick the music in {service}",
            [{"title": "Start and Copy Invite", "run": ["start", service]}])
        for service in services
    ] + [
        row(f"join {service}", "person.badge.plus", "Join a Session", f"Listen in {service}",
            [{"title": "Join", "run": ["ask-invite", service]}])
        for service in services
    ] + [
        row("server", "network", "Server", settings.read_server() or "None, only the same Wi-Fi",
            [{"title": "Change Server", "run": ["ask-server"]}]),
    ]
    return items + ([row("ended", "info.circle", ended)] if ended else [])


def host_items(status):
    invite = status.get("invite")
    if not invite:
        return [row("starting", "hourglass", "Starting…")]
    guests = status["guests"]
    copy_invite = {"title": "Copy Invite", "copy": {"text": invite}}
    end = {"title": "End Session", "run": ["stop"]}
    return [
        song_row(status, listeners(guests), [copy_invite, end]),
        row("invite", "doc.on.doc", "Copy Invite", "Works anywhere" if guests is None else "For people on the same Wi-Fi", [copy_invite, end]),
        row("stop", "stop.fill", "End Session", "", [end, copy_invite]),
    ]


def listeners(guests):
    if guests is None:
        return "Shared"
    if guests == 0:
        return "Nobody has joined yet"
    return "1 guest" if guests == 1 else f"{guests} guests"


def guest_items(status):
    leave = {"title": "Leave Session", "run": ["stop"]}
    drift = status.get("drift")
    if not status.get("connected"):
        state = "Connecting…"
    elif drift is None:
        state = "Connected"
    else:
        state = f"{abs(drift):.1f} s apart"
    return [song_row(status, state, [leave]), row("stop", "stop.fill", "Leave Session", "", [leave])]


def song_row(status, state, actions):
    song = status.get("song")
    lines = [
        {"left": [{"text": song["title"] if song else "Nothing is playing"}], "right": [{"tag": state, "color": "green"}]},
    ]
    if song:
        lines += [
            {"left": [{"text": song["artist"], "color": "secondary"}]},
            {"left": [{
                "progress": {
                    "value": min(song["position"], song["duration"]), "total": song["duration"],
                    "clock": "running" if song["playing"] else "paused",
                },
                "color": "red",
            }]},
        ]
    if status.get("problem"):
        lines.append({"left": [{"icon": "exclamationmark.triangle.fill", "text": status["problem"], "color": "orange"}]})
    return {"id": "song", "lines": lines, "actions": actions}


def row(identifier, icon, title, detail="", actions=()):
    return {
        "id": identifier,
        "lines": [{"left": [{"icon": icon}, {"text": title}], "right": [{"text": detail, "color": "secondary"}]}],
        "actions": list(actions),
    }


def failure(text):
    return {"message": {"text": text, "style": "failure"}}


COMMANDS = {"show": show, "start": start, "ask-invite": ask_invite, "join": join, "stop": stop, "ask-server": ask_server, "save-server": save_server}

if __name__ == "__main__":
    _, page_command, *action = sys.argv
    command, *arguments = action or [page_command]
    print(json.dumps(COMMANDS[command](*arguments)))
