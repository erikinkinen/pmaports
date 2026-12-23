#!/usr/bin/python3 -IB
# SPDX-License-Identifier: MIT
"""Expose a device call audio controller to libcallaudio clients."""

import re
import socket
from pathlib import Path

from gi.repository import Gio, GLib

SERVICE = "org.mobian_project.CallAudio"
OBJECT = "/org/mobian_project/CallAudio"
INTERFACE = Path("/usr/share/dbus-1/interfaces") / (SERVICE + ".xml")
PLASMA = "org.kde.telephony.DialerUtils"
PLASMA_PATH = "/org/kde/telephony/DialerUtils/tel/mm"
GNOME = "org.gnome.Calls"
DIALERS = (PLASMA, GNOME)
CONTROL = Path("/run/callaudiod-compat/control")
WIREPLUMBER = "org.freedesktop.WirePlumber1.CallAudio"
WIREPLUMBER_PATH = "/org/freedesktop/WirePlumber1/CallAudio"
TIMEOUT_MS = 4000
UNKNOWN = 255
PLASMA_FETCH = {"MicState": "fetchMute", "SpeakerState": "fetchSpeakerMode"}


def socket_request(command):
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as peer:
            peer.settimeout(TIMEOUT_MS / 1000)
            try:
                peer.connect(str(CONTROL))
            except (FileNotFoundError, ConnectionRefusedError):
                # No listener. Once connected, never retry on another backend.
                return None
            peer.sendall(b"callaudio " + command.encode("ascii"))
            return peer.recv(128)
    except OSError:
        return b"unavailable"


def decode(reply):
    # MicState is the inverse of the mute switch.
    if reply == b"idle":
        return {"AudioMode": 0, "SpeakerState": 0, "MicState": 1}
    match = re.fullmatch(
        rb"active speaker=([01]) muted=([01])",
        reply,
    )
    if not match:
        return {"AudioMode": UNKNOWN, "SpeakerState": UNKNOWN, "MicState": UNKNOWN}
    return {
        "AudioMode": 1,
        "SpeakerState": int(match[1]),
        "MicState": int(match[2] == b"0"),
    }


class CallAudio:
    def __init__(self, bus):
        self.bus = bus
        self.acquired = False
        self.state = decode(b"unavailable")
        self.info = Gio.DBusNodeInfo.new_for_xml(INTERFACE.read_text())
        self.handle = bus.register_object(
            OBJECT, self.info.lookup_interface(SERVICE), self.dispatch, self.get, None
        )

    def get(self, bus, sender, path, interface, name):
        return GLib.Variant("u", self.state[name])

    def name_acquired(self, bus, name):
        # WirePlumber admits only the current owner of the CallAudio name.
        self.acquired = True
        self.poll()

    def lookup(self, method, name, signature):
        try:
            return self.bus.call_sync(
                "org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus",
                method,
                GLib.Variant("(s)", (name,)),
                GLib.VariantType.new(signature),
                Gio.DBusCallFlags.NO_AUTO_START,
                1000,
                None,
            ).unpack()[0]
        except GLib.Error:
            return None

    def pid(self, name):
        return self.lookup("GetConnectionUnixProcessID", name, "(u)")

    def request(self, command):
        reply = socket_request(command)
        if reply is not None:
            return reply

        # Address this instance only. Discard its result if it lost the name
        # while handling the request, without replaying a control operation.
        owner = self.lookup("GetNameOwner", WIREPLUMBER, "(s)")
        if owner:
            try:
                reply = self.bus.call_sync(
                    owner,
                    WIREPLUMBER_PATH,
                    WIREPLUMBER,
                    "Request",
                    GLib.Variant("(s)", (command,)),
                    GLib.VariantType.new("(s)"),
                    Gio.DBusCallFlags.NO_AUTO_START,
                    TIMEOUT_MS,
                    None,
                ).unpack()[0]
            except GLib.Error:
                return b"unavailable"
            if self.lookup("GetNameOwner", WIREPLUMBER, "(s)") == owner:
                return reply.encode()
        return b"unavailable"

    def dialer(self, sender):
        # Plasma's QtDBus and libcallaudio's GDBus can use separate
        # connections. Resolve current owners afresh for each control.
        pid = self.pid(sender)
        if pid is not None:
            for name in DIALERS:
                if self.pid(name) == pid:
                    return name
        return None

    def refresh(self, command="status", plasma_request=None):
        state = decode(self.request(command))
        # KDE's fetchMute() treats every nonzero value, including UNKNOWN,
        # as unmuted and can write it back through libcallaudio. Its Qt
        # and GLib bus connections can process the refresh in either order.
        # Preserve a confirmed mute across a temporary loss of status.
        # An unanswered unmute may already have reached the controller.
        if (state["AudioMode"] == UNKNOWN and self.state["MicState"] == 0
                and command != "unmute"):
            state["MicState"] = 0
        changed = {
            key: GLib.Variant("u", value)
            for key, value in state.items()
            if value != self.state[key]
        }
        self.state = state
        if changed:
            self.bus.emit_signal(
                None,
                OBJECT,
                "org.freedesktop.DBus.Properties",
                "PropertiesChanged",
                GLib.Variant("(sa{sv}as)", (SERVICE, changed, [])),
            )

        # Plasma caches both toggles across calls. Refresh them after a jack
        # change, hang-up, refusal or change from another client. Never start it.
        for key, method in PLASMA_FETCH.items():
            if state[key] == UNKNOWN:
                continue
            if plasma_request and plasma_request[0] == key:
                notify = not self.matches(plasma_request)
            else:
                notify = key in changed or "AudioMode" in changed
            if notify:
                self.bus.call(
                    PLASMA,
                    PLASMA_PATH,
                    PLASMA,
                    method,
                    None,
                    None,
                    Gio.DBusCallFlags.NO_AUTO_START,
                    1000,
                    None,
                    None,
                )

    def matches(self, expected):
        key, value = expected
        return self.state[key] == value and (
            key == "AudioMode" or self.state["AudioMode"] == 1
        )

    def dispatch(self, bus, sender, path, interface, method, args, invocation):
        if not self.acquired:
            invocation.return_dbus_error(
                "org.freedesktop.DBus.Error.Failed", "CallAudio is not ready"
            )
            return
        (value,) = args.unpack()
        dialer = None
        if method == "SelectMode":
            if value not in (0, 1):
                invocation.return_dbus_error(
                    "org.freedesktop.DBus.Error.InvalidArgs", "Unknown call mode"
                )
                return
            # Only the speech controller can open, select or close a call path.
            command, expected = "status", ("AudioMode", value)
        elif not (dialer := self.dialer(sender)):
            invocation.return_dbus_error(
                "org.freedesktop.DBus.Error.AccessDenied", "Unrecognized dialer"
            )
            return
        elif method == "MuteMic":
            expected = ("MicState", int(not value))
            command = "mute" if value else "unmute"
            # A cache refresh during idle or recovery is not permission
            # to open capture. Resynchronize without replaying the toggle.
            if not value and not self.matches(("MicState", 0)):
                command = "status"
        else:
            command, expected = (
                ("speaker" if value else "auto"),
                ("SpeakerState", int(value)),
            )
        self.refresh(command, expected if dialer == PLASMA else None)
        success = self.matches(expected)
        # libcallaudio returns (FALSE, NULL) for a negative method result.
        # libcall-ui expects a GError in its asynchronous failure callback,
        # e.g. when it asks for call mode before the remote party answers.
        if not success and (dialer or self.dialer(sender)) == GNOME:
            invocation.return_dbus_error(
                "org.freedesktop.DBus.Error.Failed", "Requested call route unavailable"
            )
            return
        invocation.return_value(GLib.Variant("(b)", (success,)))

    def poll(self):
        self.refresh()
        if self.state["AudioMode"] == 1:
            GLib.timeout_add(500, self.poll)
        else:
            GLib.timeout_add_seconds(2, self.poll)
        return GLib.SOURCE_REMOVE


def main():
    loop = GLib.MainLoop()
    connection = Gio.bus_get_sync(Gio.BusType.SESSION)
    audio = CallAudio(connection)
    Gio.bus_own_name_on_connection(
        connection,
        SERVICE,
        Gio.BusNameOwnerFlags.DO_NOT_QUEUE,
        audio.name_acquired,
        lambda *args: loop.quit(),
    )
    loop.run()


if __name__ == "__main__":
    main()
