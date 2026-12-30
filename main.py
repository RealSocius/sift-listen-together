"""The commands of Sift. Sift adds the arguments of an action to those of the command."""
import json
import sys
import time

import pages
import rooms
import session
import settings
from check import check_server, report
from connections.invites import InvalidInvite, ServerInvite, decode_invite, is_server_address
from music import players
from music.player import PlayerError

START_TIMEOUT_SECONDS = 15
RETURN_SECONDS = 15 * 60
NEXT_SESSION_SECONDS = 12 * 60 * 60


def show():
    status = session.read_status()
    if status.get("role") == "host":
        return {"view": pages.host_page(status, settings.read())}
    if status.get("role") == "guest":
        return {"view": pages.guest_page(status)}
    services, problem = [], None
    try:
        services = [player.service for player in players.possible_players()]
    except PlayerError as error:
        problem = str(error)
    has_joined_room = rooms.joined_invite() is not None
    return {"view": pages.idle_page(services, problem, settings.read(), has_joined_room, status.get("ended"), status.get("last_role"))}


def start(service):
    session.start_helper("host.py", service)
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        status = session.read_status()
        if status.get("invite"):
            return copied(status["invite"], "Invite copied")
        if status.get("ended"):
            return failure(status["ended"])
        time.sleep(0.1)
    session.stop()
    return failure("The session didn’t start")


def make_new_invite():
    room = rooms.replace_hosted(settings.read()["server"])
    status = session.read_status()
    if status.get("role") == "host":
        return start(status["service"])
    return copied(room.invite.encode(), "New invite copied")


def ask_invite(service):
    return {"view": pages.invite_form(service, settings.read()["name"])}


def join(service):
    values = entered_values()
    code = values.get("invite", "").strip()
    try:
        invite = decode_invite(code)
    except InvalidInvite as error:
        return failure(str(error))
    settings.save_name(values.get("name", ""))
    if isinstance(invite, ServerInvite):
        rooms.remember_joined(invite)
    listen(service, code, RETURN_SECONDS)
    return {}


def rejoin(service):
    listen(service, rooms.joined_invite().encode(), RETURN_SECONDS)
    return {}


def wait_for_next_session(service):
    listen(service, rooms.joined_invite().encode(), NEXT_SESSION_SECONDS)
    return {}


def listen(service, invite_code, wait_seconds):
    session.start_helper("guest.py", service, invite_code, [str(wait_seconds)])


def forget():
    rooms.forget_joined()
    return {}


def stop():
    session.stop()
    return {}


def switch_skipping():
    settings.switch_skipping()
    return {}


def ask_server():
    return {"view": pages.server_form(settings.read()["server"])}


def save_server():
    try:
        settings.save_server(entered_values().get("server", ""))
    except settings.InvalidAddress:
        return failure("Enter an address like https://ntfy.example.com")
    return {}


def check():
    """The server of the current session, or else the last one this Mac used."""
    status = session.read_status()
    joined = rooms.joined_invite()
    joined_server = joined.server_address if joined else ""
    own_server = settings.read()["server"]
    is_listener = "guest" in (status.get("role"), status.get("last_role"))
    server = joined_server or own_server if is_listener else own_server or joined_server
    return show_check(server) if server else {"view": pages.check_form()}


def check_entered():
    target = entered_values().get("target", "").strip()
    if is_server_address(target):
        return show_check(target)
    try:
        invite = decode_invite(target)
    except InvalidInvite as error:
        return failure(str(error))
    if not isinstance(invite, ServerInvite):
        return failure("This invite only works in the same Wi-Fi and has no server to check")
    return show_check(invite.server_address)


def show_check(server):
    steps = check_server(server)
    return {"view": pages.check_page(steps, report(server, steps))}


def entered_values():
    return json.load(sys.stdin)["values"]


def copied(invite_code, text):
    return {"copy": {"text": invite_code}, "message": {"text": text, "style": "success"}}


def failure(text):
    return {"message": {"text": text, "style": "failure"}}


COMMANDS = {
    "show": show,
    "start": start,
    "new-invite": make_new_invite,
    "ask-invite": ask_invite,
    "join": join,
    "rejoin": rejoin,
    "wait": wait_for_next_session,
    "forget": forget,
    "stop": stop,
    "switch-skipping": switch_skipping,
    "ask-server": ask_server,
    "save-server": save_server,
    "check": check,
    "check-entered": check_entered,
}

if __name__ == "__main__":
    _, page_command, *action = sys.argv
    command, *arguments = action or [page_command]
    print(json.dumps(COMMANDS[command](*arguments)))
