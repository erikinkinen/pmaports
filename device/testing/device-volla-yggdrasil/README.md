# Volla Phone integration

The base package uses the shared kernel, U-Boot, firmware and ALSA UCM
profiles. U-Boot supplies the phone's own radio records through NVMEM.
Normal driver probe loads the shared firmware from the root filesystem.

The base package includes Alpine's `neard` for NFC. On systemd, run
`systemctl start neard.service` as root to expose the adapter on the
system bus. The service starts with polling off. The device package
leaves automatic startup to the distribution.

The base package also installs `opengps-mtk-volla` for GPS. GeoClue
connects to `/run/opengps-mtk.sock` when it needs NMEA data. The
`opengps-mtk.socket` unit starts the receiver on demand. OpenGPS
selects the MT6763 GNSS device by its kernel driver and loads its
firmware from `firmware-volla-yggdrasil`. The receiver does not need
a mobile data connection.

Wi-Fi stays associated during suspend by default on a supported station.
The boot entry enables retention and excludes the two mDNS multicast
groups from the firmware filters during sleep. NetworkManager selects
the ANY wake trigger for the MT6763 WLAN driver. An explicit connection
setting takes precedence. Set `wifi.wake-on-wlan` to `none` on a
connection to use ordinary disconnect and reconnect instead. The
driver checks calibration, firmware readiness and link state before
handing the station to firmware.

The optional `-md1` metapackage selects the shared
[`modemmanager-volla`](../modemmanager-volla/README.md) integration.
The kernel exposes the IMS interface as a secondary WWAN link.
The plugin handles early filesystem requests before the AT port exists.
The driver owns modem power and transport. U-Boot supplies a separate
root-only NVMEM archive of this handset's modem files. ModemManager
initializes private state in `/var/lib/ModemManager/mt6293/files` once,
then preserves changes across boots. It runs under the regular unit
without a board service or additional capabilities.

The plugin discovers the controller through sysfs and waits for
NetworkManager to allow networking and WWAN. Use the normal
airplane mode control or `nmcli radio wwan off` to keep the modem off
across reboots. The driver also enforces the WWAN rfkill switch.
Startup requires the verified Android 9 firmware and matching kernel.
The stock memory protection policy remains in effect until reset.

The [NetworkManager WWAN plugin](../networkmanager-volla/README.md) pulls
in the matching daemon. Switching mobile data off releases the Internet
bearer and leaves an independently managed IMS bearer connected. Switching
the WWAN radio off still powers down the entire modem.

The kernel selects deep sleep for `mem`. The BMI120 uses the identity
mount matrix provided by IIO. No display transform is applied by udev.
The build uses the shared [`volla-extlinux`](../u-boot-volla/README.md) helper.

## Call audio

The `VoiceCall` verb selects the hostless PCM2 path for GSM. ASoC and the
MT6293 driver select the speech rate and validated gain profile. Selecting
a route leaves the uplink muted until capture is explicitly enabled.
`VoiceCallIP` uses stereo DL1 and mono VUL for host-side audio at 48 kHz.
The optional IMS package enables imsd by default. Its media worker
publishes ordinary communication streams for the duration of a call.
ModemManager requests packet attachment when LTE is allowed and one
subscription is active. The daemon waits for LTE and an unlocked USIM,
then connects its IMS bearer independently of Internet data. Use the
WWAN radio switch to turn both connections off.

The `-md1` package selects `wireplumber-volla` for both GSM and IP calls.
The standard PipeWire ALSA plugin needs playback and capture mappings to
activate UCM devices. The managed GSM profiles declare DL1 and VUL for
this purpose. WirePlumber reads the UCM controls and disables the modem PCM
nodes so applications cannot use those converters during PCM2 speech.
HiFi retains its normal nodes. The IP earpiece, speaker and microphone
use internal nodes linked directly to the call streams.

The normal WirePlumber user service loads the call controller. It
selects the earpiece, wired headset or speaker for modem calls and
verifies the route before enabling capture. IP calls use the earpiece or a connected headset.
The speaker switch selects a separate UCM profile and preserves microphone
mute. The IP playback slider has seven levels and a separate playback mute.
The MT6356 uses a +4 dB receiver or a −5 dB lineout reference.
WirePlumber applies −18 to 0 dB to the mono downlink in 3 dB steps.
On the earlier two-position controls, UCM uses −40 dB at the receiver
and −10 dB at the lineout.
The `-plasma` package selects Plasma Dialer, Spacebar and the
shared CallAudio adapter. The adapter forwards GSM and IP controls over
the session bus.
