# imsd-volla

This optional package builds the [Volla fork of imsd](https://github.com/erikinkinen/imsd)
with the native MediaTek SoC backend, based on [Catcrafts imsd 1.2.7](https://forgejo.catcrafts.net/Catcrafts/imsd/src/commit/c3b7d01d433b5aca7e50cc5468dc11cd5646c44c).
The daemon owns the IMS bearer, SIP, IPsec and per-call routing.
ModemManager owns the AT port, UICC channels and SMS. The client
handles USIM authentication. On MediaTek, imsd enables the provisional
system-bus IMS provider. Dialers use
the normal ModemManager Voice and Call APIs. The original
`net.catcrafts.IMS1` interface remains available.

The service detects the backend through ModemManager. The previous `mt6293`
backend name and the earlier ModemManager plugin name `mtk` remain
usable with the same verified `mt6763-md1` driver. The MT6293 profile
specifies the interfaces, handoff paths and Gen93 management protocol.
The default startup path requests the IMS bearer through ModemManager.

The package provides `imsd` and `imsd-systemd` together. The daemon,
media worker, QMI helpers, D-Bus policy and systemd unit use their upstream paths.
Desktop startup and call control remain with the normal dialer and
ModemManager.

On December 22, 2026 Yggdrasil registered on Telia FI with the r10 and
r11 clients and ModemManager r12. The daemon handled the 401 challenge and
received a protected 200 response. Both negotiated context and QoS
queries worked on the idle IMS connection. Silent handset loopback
passed in both packet formats for AMR and AMR-WB. With r11 the packaged
firewall rule admitted the proxy's connection and both protected TCP
connections reached the established state.

On the same phone, an isolated SIP peer exposed an r11 call setup
failure when a 183 response carried `Require: timer` and
`Require: 100rel` on separate lines. The r12 client sent PRACK for
both single and repeated fields. With the cellular modem off, the
installed daemon and media worker passed outgoing AMR-WB and incoming
AMR calls over a virtual link, including PipeWire capture and playback
through ALSA null devices. The tests also exercised cancellation,
decline, rejection of a media policy request and clean shutdown.

Check initial registration, refresh, controlled shutdown and suspend
recovery separately on each new hardware and carrier combination.
VoLTE qualification requires
a real LTE voice bearer and two-way speech.

## Build

Run the following from the pmaports root. Both APKBUILDs fetch pinned
GitHub archives and verify their SHA-512 checksums.

```sh
pmbootstrap build --force modemmanager-volla
pmbootstrap build --force imsd-volla
```

For unpublished commits, add `--src ../ModemManager` and `--src ../imsd`
to the respective builds. For offline abuild use, set `SRCDEST` to an
absolute distfiles directory and run each package's `export-source`
helper against the matching sibling checkout. Verify both GitHub
archives again after publication.

The local `build-native` script builds the core partitions as one named
module for Alpine's C++23 toolchain. It compiles each backend source
separately and reuses the daemon objects in the offline tests. Package
checks cover ModemManager discovery and voice, USIM exchange, IPv6
setup, RTP policy, IPsec, media and the simulated QMI backend. To run all
nine upstream suites separately, run `sh /path/to/build-native core-tests`
in the imsd checkout. Commit daemon changes there before updating the
source pin and archive checksum here. Track the upstream version in
`pkgver` and keep `pkgrel=0`.

## Service

Use modemmanager-volla 1.25.95-r0 and device-volla-yggdrasil-md1 7-r0
or newer on Yggdrasil. The matching kernel presents the IMS interface
as a secondary WWAN link so it can appear during Connect without
triggering a modem reprobe. Upgrade the two IMS components
together with the old client stopped. The new packages require both
`modemmanager-uicc=1` and `modemmanager-bearer-pcscf=1`.
Restart ModemManager with the modem idle or reboot before starting
the new client.

The enabled `imsd.service` starts `imsd --service`. Discovery waits for
a single supported modem. With the MT6763 MD1 driver and a matching
MediaTek plugin, imsd waits for `Sim.Uicc` on the active, unlocked SIM
and LTE service. It enables the ModemManager voice provider and offers
AES-CBC. A missing or locked SIM leaves discovery idle. Local overrides
can go in the optional `/etc/imsd.env`.

An interrupted active registration can request rediscovery after local
cleanup by exiting with status 75. Systemd waits 15 seconds and limits
starts to three per five minutes. It leaves an explicit stop, an initial
refusal or an incomplete cleanup alone. Stop imsd first when stopping
ModemManager for maintenance. Allow up to 360 seconds for in-flight work.
The modem supplies registration and operator information at runtime.
The daemon requests roaming on a visited LTE network and checks that
the serving operator and roaming state stay unchanged. A change ends
the current session. A new discovery checks the modem and USIM again.

The upstream unit's `ims-pdn-up.sh` and `imsd-handover.sh` and the
`imsd-pcscf` helper are installed in `/usr/libexec`. They stay inactive
on the MT6293. The QMI backend requires `qmi-utils` on Qualcomm hardware
with the `qcom-soc` plugin and QMI on `qrtr0`. It has no Volla hardware coverage.

**Starting the service can make a live network request.** For a manual
one-shot run, use an unlocked USIM in slot 1 and one modem registered
on LTE with no active calls. Start and stop with
`systemctl start imsd.service` and `systemctl stop imsd.service`.
The client checks the modem, confirms USIM selection and requests one
dedicated IMS bearer. A matching ModemManager can also keep an ordinary
IPv4 connection on `ccmni0`. Use a network manager that releases only
its Internet bearer. A global `Simple.Disconnect("/")` also drops IMS.

On MT6293 the packaged ModemManager requests packet attachment after
powering up the radio when one SIM is present and LTE is allowed.
Leave `MT6293_AUTO_ATTACH` unset so imsd waits for LTE without racing
NetworkManager for the same packet operation. The daemon then requests
its own IMS bearer. This can use carrier service with desktop mobile
data off. Switch off WWAN to disable the radio.

The client opens a USIM channel on the selected SIM, selects EF_UST
to check access and closes the channel. IMS AKA uses a fresh channel
on the same bus connection. A change of SIM or ModemManager owner
invalidates the exchange. No dialer needs UICC permissions.

On this network the MT6293 supplies a link-local address and two IPv6
proxies. imsd reads the ordered `pcscf` array from the connected
IMS bearer's `Ip6Config` and checks the bearer, interface, source
address and proxy list throughout the session. On an empty, down
`ccmni-ims0` it disables automatic IPv6 setup, assigns the link-local
address and solicits the prefix. It checks the advertisement's source,
interface and hop limit and requires a single usable autonomous /64.
It configures a /128 and source-specific host routes to the proxies.
A default route fails setup. The daemon solicits renewal before the
preferred address lifetime ends. A change of prefix, withdrawal or expiry ends the session.

The root-only file `/run/imsd/registration` contains fixed stages and SIP
response codes. Check the protected response together with the
`registered` flag from `net.catcrafts.IMS1.GetStatus`. Keep the full
status dictionary private. IPsec state definitions go through stdin
to `ip -batch -`. SIP, audio and RTP dumps are off.

## Protected SIP traffic

On systems with `postmarketos-config-nftables`, the matching
`imsd-volla-nftables` subpackage provides [50_imsd.nft](50_imsd.nft).
When installing APKs offline, include this subpackage in the same
transaction. Confirm that the rule appears once in the input chain
after boot.

```sh
nft list chain inet filter input | grep 'MT6293 protected IMS server'
```

A successful REGISTER can coexist with a blocked inbound connection.
The proxy initiates a separate connection to the protected server port.
The rule accepts only IPsec-processed IPv6 TCP or UDP on `ccmni-ims0`
destined for port 45062. It has no effect on the ordinary mobile
interface. The kernel checks the inbound association and traffic selectors.
The rule does not open RTP ports. Media uses a connected UDP socket,
with return traffic normally admitted by connection tracking.

If a separate test firewall is in use, apply the snippet once to the
existing input chain while the modem is idle. Loading the entire stock
ruleset would flush temporary tables, including any cellular byte quota.

## Diagnostics

As root, `imsd --check-usim` tests selection of EF_UST on a temporary
channel without sending a challenge. The plugin refuses ambiguous
application directories and cards with an ISIM.

For a **live bearer check** without SIP, stop the service and run this
once as root. The test reconnects the IMS bearer, verifies the IPv6
configuration, tears it down and checks that the modem is idle.

```sh
systemd-run --wait --pipe --collect -p RuntimeDirectory=imsd \
  -p RuntimeDirectoryMode=0700 -p LimitCORE=0 -p UMask=0077 \
  -p TimeoutStopSec=360 --setenv=IMSD_BACKEND=mtk-soc \
  /usr/bin/imsd --check-bearer
```

On a kernel with the optional MD1 debugfs controls, substitute
`--check-transport` to check the Gen93 management protocol, USIM access
and the slot 1 notification before bearer creation. Normal service
startup uses AT activation. The experimental `--gen93` mode attempts a
live session via Gen93 instead. During Connect the optional
`/run/imsd/activate` socket accepts only the pinned ModemManager process
and exact bearer path. The hardware rejected the earlier Gen93 request.
Only simulated positive replies have passed the full exchange.

## Testing a call

The MediaTek backend defaults to `MM_IMS_PROVIDER=1`. The
[ModemManager provider](../modemmanager-volla/README.md#experimental-external-ims-voice-provider)
accepts requests only from the current ModemManager owner. Check
`Call.AudioPath` on a call created through ModemManager. Confirm
IMS registration, LTE access and the [voice bearer status](../modemmanager-volla/README.md#ims-voice-bearer-observation)
independently. To exercise native service alone, stop imsd while idle
and create a fresh call. Setting `MM_IMS_PROVIDER=0` in
`/etc/imsd.env` also disables the integration on the next service start.

During host-side calls the media worker opens one PipeWire connection
under the active user and creates mono playback and capture streams.
Both advertise `media.role=Communication` with the same group. The
session manager selects the card, profile and mute state. No permanent
virtual sink, source or audio service override is required. Install the
matching WirePlumber and UCM packages together on Yggdrasil.

On a restricted test network an independent root-owned policy listener
can authorize one RTP peer and observe packet counters. With
`MT6293_RTP_POLICY=1` the daemon requires this listener at
`/run/imsd/rtp-policy` before media starts. The protocol is documented
in the imsd source tree. Loss of the policy connection stops the media
worker. The default service has no dependency on the listener.

## Media and shutdown

The daemon binds UDP port 50004 on the IMS interface, checks table 1074
and rule priority 10740 are free and installs a policy for the negotiated
IPv6 peer and port pair. The route and firewall request use the same
normalized address even if the SDP uses padded fields or uppercase hex.
The daemon passes a connected socket directly to
`/usr/libexec/imsd-media`. Reaping the child releases the media policy.
The SIP proxy routes stay in place during the call.

Losing the original bearer, link or LTE registration stops the
session. On orderly shutdown imsd removes its IPsec entries, releases
its routes and addresses, restores the interface settings, disconnects
and deletes its bearer. Restoring IPv6 address generation can recreate
a link-local address. imsd only removes kernel-generated link-local
addresses from the same down interface it found empty at startup.
