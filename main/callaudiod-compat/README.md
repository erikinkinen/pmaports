# callaudiod-compat

A session D-Bus adapter for dialers that use libcallaudio. Install it
explicitly on devices where a separate controller owns call routing.
It provides the callaudiod dependency and uses the existing client library.
The optional systemd user unit and D-Bus activation start the same process.

## Socket controller

Provide a Unix `SOCK_SEQPACKET` listener at `/run/callaudiod-compat/control`.
The controller owns hardware access. Authenticate the connecting user with
`SO_PEERCRED` and check the local session before accepting requests. A
controller can expose this path as an alias of its existing socket.

Each connection carries one ASCII request and one reply without a line
terminator. The client closes the connection after four seconds on timeout.
Return the actual state after processing a request.

| Request | Action |
| --- | --- |
| `callaudio status` | Read current state. Never start a call or open a route. |
| `callaudio speaker` | Request speakerphone. |
| `callaudio auto` | Restore automatic output selection. |
| `callaudio mute` | Mute the microphone. |
| `callaudio unmute` | Restore the microphone for this call. |

## WirePlumber controller

If the socket is missing or refuses the connection, the adapter uses the
session bus. Other socket errors and all replies from a connected socket
are final. A command is never replayed on another controller.

On the session bus, implement `org.freedesktop.WirePlumber1.CallAudio` as
both the bus name and the interface at
`/org/freedesktop/WirePlumber1/CallAudio`. The `Request(s) → s` method
accepts the same commands without the `callaudio ` prefix. Accept requests
only from the current owner of `org.mobian_project.CallAudio`. The adapter
waits until it owns that name before its first status request. It addresses
the controller by its unique name without activating it and discards a
reply if the owner changed. Name lookups time out after one second and
the method call after four seconds.

## Shared state

Reply with `idle`, `unavailable` or `active speaker=0 muted=1`, with each flag set to
0 or 1. A missing controller, a denied request or any unrecognized reply
produces unknown state. The adapter checks process ownership of the Plasma
Dialer and GNOME Calls bus names for control requests. Only the device
controller determines when an audio route may be opened.

Plasma can send a microphone command when refreshing its display. During
a temporary loss of controller status, the adapter preserves a previously
confirmed mute in `MicState` and marks `AudioMode` unknown. This keeps
Plasma from interpreting an unknown mic state as an instruction to unmute.
An unmute request outside a confirmed active, muted state only refreshes
status. If the controller fails to answer a dispatched unmute, the adapter
reports unknown mic state because the command may have taken effect.

The adapter polls every 500 ms while active and about every two seconds
otherwise. Run `python3 -IB test-callaudio.py` to exercise both controllers
on a private session bus with simulated dialers and the distribution
libcallaudio.
