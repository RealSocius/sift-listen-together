"""What Sift shows."""
from connections.messages import NOT_FOUND, PLAYING, PROBLEM

NEW_INVITE = {
    "title": "New Invite", "run": ["new-invite"],
    "confirm": "Make a new invite? The old one stops working, and everybody needs the new one to listen again.",
}
CHECK = {"title": "Check Connection", "run": ["check"]}
STOP_HOSTING = {"title": "End Session", "run": ["stop"]}
LEAVE = {"title": "Leave Session", "run": ["stop"]}


def list_page(items, title="Listen Together", **details):
    return {"type": "list", "title": title, "sections": [{"items": items}], **details}


def idle_page(services, problem, settings, has_joined_room, ended, last_role):
    if problem:
        return list_page([row("problem", "exclamationmark.triangle.fill", problem)], refresh=1)
    server = settings["server"]
    rejoin = [
        row(f"rejoin {service}", "arrow.clockwise", "Rejoin the Last Session", f"Listen in {service}", [
            {"title": "Rejoin", "run": ["rejoin", service]},
            {"title": "Wait for the Next Session", "run": ["wait", service]},
            CHECK,
            {"title": "Forget This Host", "run": ["forget"], "confirm": "Forget this host? You need the invite to join again."},
        ])
        for service in services if has_joined_room
    ]
    start = [
        row(f"start {service}", "play.circle.fill", "Start a Session", f"You pick the music in {service}",
            [{"title": "Start and Copy Invite", "run": ["start", service]}] + ([NEW_INVITE] if server else []))
        for service in services
    ]
    join = [
        row(f"join {service}", "person.badge.plus", "Join a Session", f"Listen in {service}",
            [{"title": "Join", "run": ["ask-invite", service]}])
        for service in services
    ]
    options = [
        row("server", "network", "Server", server or "None, only the same Wi-Fi", [{"title": "Change Server", "run": ["ask-server"]}]),
        row("check", "stethoscope", "Check Connection", "To find out why joining fails", [CHECK]),
    ]
    last_end = [row("ended", "info.circle", ended)] if ended else []
    is_listener = last_role == "guest"
    return list_page(last_end + (rejoin + start if is_listener else start + rejoin) + join + options, refresh=1)


def host_page(status, settings):
    invite = status.get("invite")
    if not invite:
        return list_page([row("starting", "hourglass", "Starting…")], refresh=1)
    guests = status["guests"]
    copy_invite = {"title": "Copy Invite", "copy": {"text": invite}}
    is_on = settings["skips_missing_songs"]
    actions = [copy_invite, STOP_HOSTING] + ([NEW_INVITE, CHECK] if settings["server"] else [])
    count = "Nobody has joined yet" if not guests else "1 guest" if len(guests) == 1 else f"{len(guests)} guests"
    return list_page([
        song_row(status, count, "green" if guests else "secondary", actions),
        *(guest_row(number, guest) for number, guest in enumerate(guests)),
        row("invite", "doc.on.doc", "Copy Invite", "Also works next time" if settings["server"] else "For people on the same Wi-Fi", actions),
        row("skip", "forward.end.fill", "Skip Songs No Guest Has", "On" if is_on else "Off",
            [{"title": "Turn Off" if is_on else "Turn On", "run": ["switch-skipping"]}]),
        row("stop", "stop.fill", "End Session", "", [STOP_HOSTING, copy_invite]),
    ], refresh=1)


def guest_row(number, guest):
    apart = guest["apart"]
    texts = {
        PLAYING: ("Listening" if apart is None else f"{abs(apart):.1f} s apart", "green"),
        NOT_FOUND: ("Song not found", "orange"),
        PROBLEM: ("Problem with the music app", "orange"),
    }
    text, color = texts.get(guest["state"], ("Connected", "secondary"))
    return {
        "id": f"guest {number}",
        "lines": [{"left": [{"icon": "person.fill"}, {"text": guest["name"]}], "right": [{"text": text, "color": color}]}],
        "actions": [],
    }


def guest_page(status):
    drift = status.get("drift")
    if status.get("connected"):
        text, color = "Connected" if drift is None else f"{abs(drift):.1f} s apart", "green"
    elif status.get("was_connected"):
        text, color = "Waiting for the host to come back…", "orange"
    else:
        text, color = "Waiting for the host…", "secondary"
    return list_page([
        song_row(status, text, color, [LEAVE, CHECK]),
        row("stop", "stop.fill", "Leave Session", "", [LEAVE]),
        row("check", "stethoscope", "Check Connection", "", [CHECK]),
    ], refresh=1)


def song_row(status, state, color, actions):
    song = status.get("song")
    lines = [{"left": [{"text": song["title"] if song else "Nothing is playing"}], "right": [{"tag": state, "color": color}]}]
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
    if status.get("notice"):
        lines.append({"left": [{"icon": "forward.end.fill", "text": status["notice"], "color": "secondary"}]})
    if status.get("problem"):
        lines.append({"left": [{"icon": "exclamationmark.triangle.fill", "text": status["problem"], "color": "orange"}]})
    return {"id": "song", "lines": lines, "actions": actions}


def invite_form(service, name):
    return form("Join a Session", "Join", ["join", service], [
        {"id": "invite", "type": "text", "title": "Invite", "help": "From the person who picks the music. Their songs replace your queue."},
        {"id": "name", "type": "text", "title": "Your name", "value": name, "help": "Shown to the host."},
    ])


def server_form(server):
    return form("Server", "Save", ["save-server"], [{
        "id": "server", "type": "text", "title": "Address", "placeholder": "https://ntfy.example.com", "value": server,
        "help": "Of an ntfy server for the sessions you host. Empty means directly in the same Wi-Fi. A new address needs a new invite.",
    }])


def check_form():
    return form("Check Connection", "Check", ["check-entered"], [{
        "id": "target", "type": "text", "title": "Invite or server address", "help": "Only used to find the server.",
    }])


def check_page(steps, report):
    copy_result = {"title": "Copy Result", "copy": {"text": report}}
    items = [step_row(step, copy_result) for step in steps]
    return list_page(items + [row("copy", "doc.on.doc", "Copy Result", "Without your invite", [copy_result])], title="Check Connection")


def step_row(step, action):
    icon, color = ("checkmark.circle.fill", "green") if step.is_fine else ("xmark.circle.fill", "red")
    return {
        "id": step.name,
        "lines": [{"left": [{"icon": icon, "color": color}, {"text": step.name}]}, {"left": [{"text": step.detail, "color": "secondary"}]}],
        "actions": [action],
    }


def form(title, button, command, fields):
    return {"type": "form", "title": title, "fields": fields, "submit": {"title": button, "run": command}}


def row(identifier, icon, title, detail="", actions=()):
    return {
        "id": identifier,
        "lines": [{"left": [{"icon": icon}, {"text": title}], "right": [{"text": detail, "color": "secondary"}]}],
        "actions": list(actions),
    }
