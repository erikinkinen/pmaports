# SPDX-License-Identifier: MIT
"""Private session bus with socket and WirePlumber controllers. Run with python3 -IB.

Requires dbus-daemon, dbus-python, PyGObject and libcallaudio 0.1.99.
"""

import ctypes
import importlib.util
import multiprocessing
import socket
import socketserver
import tempfile
import threading
import time
from pathlib import Path

import dbus.mainloop.glib
import dbus.service
from gi.repository import Gio, GLib

ROOT = Path(__file__).resolve().parent
SERVICE = "org.mobian_project.CallAudio"
OBJECT = "/org/mobian_project/CallAudio"
PLASMA = "org.kde.telephony.DialerUtils"
GNOME = "org.gnome.Calls"
Process = multiprocessing.get_context("spawn").Process


def service(control):
    spec = importlib.util.spec_from_file_location(
        "callaudio", ROOT / "callaudiod-compat.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.CONTROL = Path(control)
    module.INTERFACE = ROOT / (SERVICE + ".xml")
    module.main()


class Speech(socketserver.UnixStreamServer):
    socket_type = socket.SOCK_SEQPACKET
    active = False
    error = None
    headset = speaker = muted = False

    def __init__(self, path):
        super().__init__(path, Request)
        self.commands = []


class Request(socketserver.BaseRequestHandler):
    def handle(self):
        speech = self.server
        prefix, command = self.request.recv(64).split(b" ", 1)
        assert prefix == b"callaudio"
        assert command in (b"status", b"mute", b"unmute", b"speaker", b"auto")
        if command != b"status":
            speech.commands.append(command)
        if speech.error is not None:
            self.request.sendall(speech.error)
        elif not speech.active:
            self.request.sendall(b"idle")
        else:
            if command in (b"speaker", b"auto"):
                speech.speaker = command == b"speaker"
            if command in (b"mute", b"unmute"):
                speech.muted = command == b"mute"
            if speech.headset:
                speech.speaker = False
            self.request.sendall(
                f"active speaker={int(speech.speaker)} muted={int(speech.muted)}".encode()
            )


# Starting the Python service under QEMU can take longer than a D-Bus
# round trip. Give only the initial service startup a separate deadline.
STARTUP_TIMEOUT = 20


def wait_for(predicate, timeout=5):
    context = GLib.MainContext.default()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        while context.pending():
            context.iteration(False)
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("D-Bus timeout")


def check(lib, mode, speaker, mic):
    wait_for(
        lambda: (
            (
                lib.call_audio_get_audio_mode(),
                lib.call_audio_get_speaker_state(),
                lib.call_audio_get_mic_state(),
            )
            == (mode, speaker, mic)
        )
    )


def gnome_calls():
    # Even if Plasma is running, a separate process can't act on its behalf.
    session = dbus.SessionBus(private=True)
    api = dbus.Interface(session.get_object(SERVICE, OBJECT), SERVICE)
    refused(api.MuteMic, True)
    refused(api.EnableSpeaker, True)
    session.close()

    # GApplication and the async libcall-ui API share a GDBus connection.
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    acquired = []
    owner = Gio.bus_own_name_on_connection(
        bus,
        GNOME,
        Gio.BusNameOwnerFlags.DO_NOT_QUEUE,
        lambda *args: acquired.append(True),
        None,
    )
    wait_for(lambda: acquired)
    lib = ctypes.CDLL("libcallaudio-0.1.so.0")
    assert lib.call_audio_init(None)
    results = []

    @ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
    def finished(success, error, data):
        results.append((success, error))

    # A refused mode change must supply a real GError to libcall-ui.
    assert lib.call_audio_select_mode_async(0, finished, None)
    wait_for(lambda: results)
    success, error = results.pop()
    assert not success and error
    for method in (
        lib.call_audio_select_mode_async,
        lib.call_audio_enable_speaker_async,
        lib.call_audio_mute_mic_async,
    ):
        assert method(1, finished, None)
        wait_for(lambda: results)
        assert results.pop() == (1, None)
    check(lib, 1, 1, 0)
    lib.call_audio_deinit()
    Gio.bus_unown_name(owner)


def toggle_from_gnome(speech, lib):
    client = Process(target=gnome_calls)
    client.start()
    client.join(10)
    if client.is_alive():
        client.kill()
        client.join()
    assert client.exitcode == 0
    check(lib, 1, 1, 0)
    assert speech.commands == [b"speaker", b"mute"]
    speech.commands.clear()


class Plasma(dbus.service.Object):
    def __init__(self, bus):
        super().__init__(bus, "/org/kde/telephony/DialerUtils/tel/mm")
        self.fetch = []

    @dbus.service.method(PLASMA)
    def fetchSpeakerMode(self):
        self.fetch.append("speaker")

    @dbus.service.method(PLASMA)
    def fetchMute(self):
        self.fetch.append("mute")

    def expect(self, *toggles):
        wait_for(lambda: set(self.fetch) == set(toggles))
        self.fetch.clear()


def refused(method, value, reason="AccessDenied"):
    try:
        method(value)
    except dbus.DBusException as error:
        assert error.get_dbus_name() == "org.freedesktop.DBus.Error." + reason
    else:
        raise AssertionError("expected " + reason)


def run(speech):
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    session = dbus.SessionBus(private=True)
    wait_for(lambda: session.name_has_owner(SERVICE), STARTUP_TIMEOUT)
    api = dbus.Interface(session.get_object(SERVICE, OBJECT), SERVICE)
    lib = ctypes.CDLL("libcallaudio-0.1.so.0")
    assert lib.call_audio_init(None)
    check(lib, 0, 0, 1)
    refused(api.SelectMode, dbus.UInt32(2), "InvalidArgs")
    assert not api.SelectMode(dbus.UInt32(1))
    refused(api.MuteMic, True)
    refused(api.EnableSpeaker, True)
    assert not speech.commands

    speech.active = True
    assert not api.SelectMode(dbus.UInt32(0))
    check(lib, 1, 0, 1)
    toggle_from_gnome(speech, lib)
    assert not session.name_has_owner(PLASMA)
    refused(api.MuteMic, False)
    speech.active = False
    speech.speaker = speech.muted = False
    assert api.SelectMode(dbus.UInt32(0))
    check(lib, 0, 0, 1)

    # QtDBus owns DialerUtils separately from libcallaudio.
    plasma = Plasma(session)
    assert session.request_name(PLASMA) == 1
    speech.active = True
    assert api.SelectMode(dbus.UInt32(1))
    check(lib, 1, 0, 1)
    plasma.expect("speaker", "mute")
    toggle_from_gnome(speech, lib)
    plasma.expect("speaker", "mute")
    assert lib.call_audio_enable_speaker(0, None)
    assert lib.call_audio_mute_mic(0, None)
    check(lib, 1, 0, 1)
    assert speech.commands == [b"auto", b"unmute"]
    assert not plasma.fetch
    speech.commands.clear()

    speech.active = True
    assert lib.call_audio_enable_speaker(1, None)
    assert lib.call_audio_mute_mic(1, None)
    check(lib, 1, 1, 0)
    speech.headset = True
    check(lib, 1, 0, 0)
    plasma.expect("speaker")
    assert not api.EnableSpeaker(True)
    plasma.expect("speaker")
    speech.active = False
    assert lib.call_audio_select_mode(0, None)
    check(lib, 0, 0, 1)
    plasma.expect("speaker", "mute")
    session.release_name(PLASMA)
    refused(api.MuteMic, False)
    refused(api.EnableSpeaker, True)
    assert speech.commands == [b"speaker", b"mute", b"speaker"]

    for speech.error in (
        b"denied",
        b"waiting",
        b"changed",
        b"failed",
        b"blocked",
        b"",
        b"active speaker=2 muted=0",
        b"active speaker=1 muted=2",
        b"active speaker=1 muted=1 extra",
    ):
        assert not api.SelectMode(dbus.UInt32(1))
        check(lib, 255, 255, 255)
    speech.error = None
    check(lib, 0, 0, 1)
    Path(speech.server_address).unlink()
    assert not api.SelectMode(dbus.UInt32(1))
    check(lib, 255, 255, 255)
    lib.call_audio_deinit()
    session.close()


WIREPLUMBER = "org.freedesktop.WirePlumber1.CallAudio"
WP_PATH = "/org/freedesktop/WirePlumber1/CallAudio"


class WirePlumber(dbus.service.Object):
    def __init__(self):
        self.bus = dbus.SessionBus(private=True)
        super().__init__(self.bus, WP_PATH)
        self.requests = []
        self.reply = "idle"
        self.hold = False
        self.pending = None

    def claim(self):
        assert self.bus.request_name(WIREPLUMBER) == 1

    def release(self):
        assert self.bus.release_name(WIREPLUMBER) == 1

    @dbus.service.method(
        WIREPLUMBER, in_signature="s", out_signature="s",
        async_callbacks=("success", "failure"), message_keyword="message",
    )
    def Request(self, command, success, failure, message=None):
        assert message.get_sender() == self.bus.get_name_owner(SERVICE)
        assert message.get_destination() == self.bus.get_unique_name()
        assert not message.get_auto_start()
        assert command in ("status", "speaker", "auto", "mute", "unmute")
        self.requests.append(command)
        if self.hold and command != "status":
            self.pending = success
        elif self.reply is None:
            failure(dbus.DBusException("Controller unavailable"))
        else:
            success(self.reply)

    def commands(self):
        return [command for command in self.requests if command != "status"]


def invoke(method, *args):
    # Pump the private service while the adapter waits for its reply.
    result = []
    method(*args, reply_handler=result.append, error_handler=result.append)
    wait_for(lambda: result)
    if isinstance(result[0], Exception):
        raise result[0]
    return result[0]


def run_wireplumber(control):
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    session = dbus.SessionBus(private=True)
    first, second = WirePlumber(), WirePlumber()
    first.claim()
    child = Process(target=service, args=(control,))
    child.start()
    try:
        wait_for(lambda: first.requests, STARTUP_TIMEOUT)
        assert first.requests[0] == "status"
        proxy = session.get_object(SERVICE, OBJECT, introspect=False)
        api = dbus.Interface(proxy, SERVICE)
        properties = dbus.Interface(proxy, dbus.PROPERTIES_IFACE)

        def state():
            values = invoke(properties.GetAll, SERVICE)
            return tuple(values[k] for k in ("AudioMode", "SpeakerState", "MicState"))

        assert state() == (0, 0, 1)
        assert not invoke(api.SelectMode, dbus.UInt32(1))
        refused(api.MuteMic, True)
        refused(api.EnableSpeaker, True)
        assert not first.commands()
        assert session.request_name(PLASMA) == 1
        for method, value, reply, expected in (
            (api.EnableSpeaker, True, "active speaker=1 muted=0", (1, 1, 1)),
            (api.MuteMic, True, "active speaker=1 muted=1", (1, 1, 0)),
            (api.EnableSpeaker, False, "active speaker=0 muted=1", (1, 0, 0)),
            (api.MuteMic, False, "active speaker=0 muted=0", (1, 0, 1)),
        ):
            first.reply = reply
            assert invoke(method, value)
            assert state() == expected
        assert first.commands() == ["speaker", "mute", "auto", "unmute"]
        first.reply = "idle"
        wait_for(lambda: state() == (0, 0, 1))
        print("PASS authorized WirePlumber status, speaker, auto, mute, unmute and hang-up polling")

        for first.reply in ("unavailable", "active speaker=2 muted=0", None):
            assert not invoke(api.SelectMode, dbus.UInt32(1))
            assert state() == (255, 255, 255)

        # Once the old socket accepts, a negative or empty reply is final.
        with Speech(control) as speech:
            speech.active = True
            threading.Thread(target=speech.serve_forever, daemon=True).start()
            try:
                assert invoke(api.EnableSpeaker, True)
                for speech.error in (b"unavailable", b""):
                    assert not invoke(api.EnableSpeaker, True)
                assert speech.commands == [b"speaker"] * 3
            finally:
                speech.shutdown()
        assert first.commands() == ["speaker", "mute", "auto", "unmute"]
        # A stale socket with no listener is safe to skip.
        first.reply = "active speaker=0 muted=1"
        assert invoke(api.MuteMic, True)
        assert first.commands()[-1] == "mute"
        Path(control).unlink()
        print("PASS socket precedence, refusal before send and no retry after dispatch")

        # A successful reply from a displaced controller cannot confirm
        # state in its successor. Do not retry the command on that successor.
        first.hold = True
        result = []
        api.EnableSpeaker(True, reply_handler=result.append, error_handler=result.append)
        wait_for(lambda: first.pending)
        first.release()
        second.claim()
        first.pending("active speaker=1 muted=0")
        wait_for(lambda: result)
        assert result == [False]
        assert first.commands()[-1] == "speaker" and not second.commands()
        wait_for(lambda: state() == (0, 0, 1))
        second.release()
        assert not invoke(api.SelectMode, dbus.UInt32(0))
        assert state() == (255, 255, 255)
        second.claim()
        wait_for(lambda: state() == (0, 0, 1))
        print("PASS owner pinning, stale reply rejection and controller restart")

        second.reply = "unavailable"
        second.hold = True
        started = time.monotonic()
        assert not invoke(api.MuteMic, True)
        assert time.monotonic() - started >= 3
        assert second.pending and second.commands() == ["mute"]
        second.pending("active speaker=0 muted=1")
        assert state() == (255, 255, 255)
        print("PASS bounded WirePlumber timeout and ignored late success")

        # KDE can echo fetchMute() as MuteMic(false) when libcallaudio
        # sees UNKNOWN. Exercise loss, recovery and an explicit unmute.
        second.hold = False
        second.reply = "active speaker=0 muted=1"
        assert invoke(api.SelectMode, dbus.UInt32(1))
        assert state() == (1, 0, 0)
        previous = second.commands()
        second.reply = "unavailable"
        for _ in range(2):
            assert not invoke(api.SelectMode, dbus.UInt32(1))
            assert state() == (255, 255, 0)
        second.reply = "active speaker=0 muted=1"
        assert not invoke(api.MuteMic, False)
        assert state() == (1, 0, 0)
        assert second.commands() == previous
        second.reply = "active speaker=0 muted=0"
        assert invoke(api.MuteMic, False)
        assert state() == (1, 0, 1)
        assert second.commands() == previous + ["unmute"]

        # A lost reply to a dispatched unmute cannot confirm mute.
        second.reply = "active speaker=0 muted=1"
        assert invoke(api.MuteMic, True)
        second.reply = "unavailable"
        assert not invoke(api.MuteMic, False)
        assert state() == (255, 255, 255)
        assert second.commands() == previous + ["unmute", "mute", "unmute"]
        second.reply = "idle"
        assert invoke(api.SelectMode, dbus.UInt32(0))
        assert state() == (0, 0, 1)
        assert not invoke(api.MuteMic, False)
        assert second.commands() == previous + ["unmute", "mute", "unmute"]
        print("PASS mute retained during status loss, explicit unmute and lost reply")
    finally:
        child.terminate()
        child.join()
        session.close()
        first.bus.close()
        second.bus.close()


if __name__ == "__main__":
    bus = Gio.TestDBus.new(Gio.TestDBusFlags.NONE)
    bus.up()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Process(target=run_wireplumber, args=(tmp + "/control",))
            fixture.start()
            fixture.join()
            assert fixture.exitcode == 0
        with tempfile.TemporaryDirectory() as tmp, Speech(tmp + "/control") as speech:
            threading.Thread(target=speech.serve_forever, daemon=True).start()
            child = Process(target=service, args=(speech.server_address,))
            child.start()
            try:
                run(speech)
            finally:
                child.terminate()
                child.join()
                speech.shutdown()
    finally:
        bus.down()
    print("PASS CallAudio on private D-Bus with Plasma Dialer and GNOME Calls peers")
