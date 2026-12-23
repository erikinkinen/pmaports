# WirePlumber for Volla phones

This package builds the [WirePlumber fork](https://github.com/erikinkinen/wireplumber)
as a versioned provider of `wireplumber`. It includes the session manager,
wpctl, wpexec, modules, scripts, shared library, introspection data and
the usual systemd user units. The files use WirePlumber's standard paths.
No additional service or search path overrides are required.

The session manager discovers call routing from ALSA UCM values.
On a managed card it reserves untargeted duplex streams with
`media.role=Communication` for the `VoiceCallIP` profile. The policy
groups streams by PipeWire client and optional `node.group`. It never
combines playback from one client with capture from another. Explicit
targets and ordinary media keep their normal routing. A hostless call
uses the modem's `AudioPath` and the separate `VoiceCall` controls.

The controller verifies the active profile and jack state before
enabling capture. Hardware control names and calibrated playback levels
live in alsa-ucm-conf. The existing session bus interface serves the
CallAudio adapter. Microphone mute removes the capture link while
preserving playback. There are no provider-specific endpoint names,
permanent loopbacks or extra session configuration files.

Run `pmbootstrap build --force wireplumber-volla`. For an unpublished
commit, set `SRCDEST` to the distfiles directory and run `export-source`
from this directory. The helper verifies the archive digest.
