# Shared Volla ModemManager

The [Volla fork of ModemManager](https://github.com/erikinkinen/ModemManager)
carries the `mtk-soc` plugin and IMS provider changes. This package provides
the complete ModemManager installation for aarch64. The daemon, mmcli,
libmm-glib, introspection data, D-Bus policy, udev rules and systemd unit
are built from the same commit. The daemon uses the standard
`/usr/sbin/ModemManager` path. The service keeps the upstream capability set and disables core dumps. The postmarketOS UI package supplies
the quick suspend and resume option.

The built-in `mtk-soc` plugin matches the `mt6763-md1` driver. The
upstream `mtk` plugin continues to handle T7xx devices. Shared SoC code
manages subscriptions, radio, voice, messaging and CMUX. The Gen93 code
handles packet contexts, IMS activation, network modes and the filesystem
protocol. The MT6293 profile supplies the channel map, controller and
storage layout. Yggdrasil is the only device with hardware test coverage.

The kernel driver owns modem power and transport. U-Boot verifies the
stock secure firmware and supplies modem records through root-only NVMEM.
The plugin imports them into `/var/lib/ModemManager/mt6293/files` once and
keeps changes private to the handset. The daemon needs no factory mounts,
extra capabilities or hardware-specific systemd overrides. The kernel
places the dedicated IMS endpoint under the modem's WWAN device. This
lets ModemManager treat it as a secondary link during bearer setup.
Use the matching kernel before upgrading from the udev-based setup.

The plugin checks the misc controller's device number and parent driver
before starting. It checks NetworkManager's networking and WWAN preferences
before preparing storage and again before startup. A missing or invalid reply defers
startup. The explicit `MM_MT6293_ENABLE=1` mode works without
NetworkManager. Both modes respect kernel rfkill.

## Build

The APKBUILD fetches the pinned commit from GitHub. Run the package
build from the pmaports root.

```sh
pmbootstrap build --force modemmanager-volla
```

For an unpublished commit, build from the sibling checkout.

```sh
pmbootstrap build --force --src ../ModemManager modemmanager-volla
```

For offline abuild use,
`device/testing/modemmanager-volla/export-source` generates the archive
from the pinned Git object in the sibling checkout and verifies its
SHA-512 checksum. Set `SRCDEST` to an absolute distfiles directory.
Verify the GitHub download against the same checksum after publication.

## Incoming circuit-switched calls on MT6293

The `mtk-soc` plugin handles incoming call indications on the primary AT port.
During voice setup it queries `+EAIC` and switches mode 3 to mode 2 so
the modem can present a call before the first outgoing dial. The plugin
acknowledges each new indication with its call index and sequence.
Answering still requires the separate ModemManager Call.Accept action.

On voice shutdown the plugin restores the previous mode if it changed
it. Other initial modes are preserved. No extra service or dialer
configuration is required.

## Experimental external IMS voice provider

ModemManager watches the system bus for the root-owned
`org.freedesktop.ModemManager1.IMSProvider` service. Its contract is
installed in `/usr/share/dbus-1/interfaces`. ModemManager never starts
the provider. A compatible [imsd](../imsd-volla/README.md) supplies
registration and call snapshots for its exact modem object. Operations
and signals are bound to that service instance.

Applications use the usual `Modem.Voice` and `Call` APIs. Ordinary outgoing
numbers can use registered IMS. Emergency and short codes, absence of the
provider and lack of IMS registration leave dialing with the native modem.
If registration is lost before Start, the same pending call can use the
native path. After dispatch to IMS there is no automatic second dial,
including on an ambiguous error or timeout. An established call stays
with its original transport. Losing the provider ends its calls.

The provisional read-only `org.freedesktop.ModemManager1.Call.AudioPath`
property is `modem` or `ip`. On Yggdrasil the corresponding ALSA UCM
verbs are `VoiceCall` and `VoiceCallIP`. The session manager can use this
property to select the route for an active call.
A call's path alone cannot confirm LTE registration or a voice bearer.
The current protocol covers ordinary single calls, answer, decline,
release and DTMF. SMS stays native.

## MT6293 dedicated IMS bearer

The MT6293 backend keeps IMS requests separate from the default data
port. It accepts an explicit `apn=ims,apn-type=ims,ip-type=ipv4v6`
request on registered LTE with no active IMS reporting session or call.
ModemManager permits one ordinary IPv4 bearer and one dedicated IMS
bearer. It serializes activation and teardown, checks the peer's address
and mapping and rejects unrecognized active contexts. CID 0 is valid.
The package does not initiate IMS registration.

Use a separate bearer path for each connection. Disconnecting all
bearers also tears down IMS. With NetworkManager 1.58.0, ordinary data
deactivation can send this global request. The [Volla NetworkManager
package](../networkmanager-volla/README.md) targets its own bearer.
The `modemmanager-mt6293-dual-bearer=1` capability identifies this
implementation even when single-bearer packages have the same version.
Both data and IMS accept visited networks when the bearer permits
roaming. Modem replies may include a complete MCC and MNC suffix on
the requested APN, including the home operator for home-routed traffic.

The backend reads the voice preference (`+CEVDP?`) and network voice
indication (`+CIREP?`). It requires both IMS and circuit-switched voice
to be allowed, and a positive network indication for voice over packet
service. It leaves the preference and reporting setting unchanged.

The [MT6293 backend in imsd](../imsd-volla/README.md) opts in to the
Android reference sequence for one bearer by placing its exact D-Bus
path in the private `/run/imsd/at-bearer` file during `Bearer.Connect`.
Use imsd-volla 1.2.7-r0 or newer with `imsd.service`. The plugin
locks the APN table, sets the IMS profile, releases the lock, enables
reporting and applies the six-field voice configuration. If no context
appears within ten seconds, it rechecks the request, domain, packet
voice support, call list and packet contexts before issuing one
`+EAPNACT` for IMS. A conflicting event or cancellation aborts setup.
Each `+CGACT` record may come with its own CRLF framing. Before
explicit activation the only permitted active context is the verified
Internet bearer. The firmware can return feature notifications at the
first poll. With data already connected, a matching address alongside
these notifications permits one fresh address query. The follow-up
and the final inventory must both confirm the same peer. An invalid
context or a changed peer aborts setup.

An unmarked connection retains the automatic setup path. In the
experimental Gen93 mode, imsd listens on `/run/imsd/activate` during
connection. Neither explicit path retries through the other.

The plugin matches the activation and context IDs, the interface
transaction and the IPv6 identifiers in `+EIF` and `+CGPADDR`. It
reads P-CSCF addresses from the proxy fields in `+CGCONTRDP`. It
publishes the matching link-local address and /64 prefix for host
SLAAC in the bearer IPv6 configuration, together with the ordered
`pcscf` string array. imsd checks the interface and configures the
IPv6 link before starting SIP. DNS and proxy addresses are independent.

On explicit disconnect or a failed activation, the plugin queries
the current context again, releases only a matching IMS context and
checks the dynamic and active context lists before restoring reporting.
A timeout can occur after the modem has already applied a request.
The rollback path includes this case. A successful bearer connection
alone says nothing about SIP registration or voice service.

## IMS voice bearer observation

For lab checks start ModemManager with `MM_MTK_GEN93_MONITOR_VOICE=1`
before activating IMS. This enables secondary context and QoS queries
and writes numeric result classes and counters to the service journal,
tagged with the bearer object path. Normal startup skips this polling.
The modem can refuse either query. The monitor leaves call setup alone
and backs off when queries fail.

Compare a baseline before Dial with samples during the active call.
Require `active=1` with an increase in `confirmations` for QCI 1 on a
secondary context associated with this IMS bearer. A modification event,
`dedicated=1` alone or an IMS registration cannot establish that result.
After HangUp check `active=0` and an increase in `releases`. Disconnect
stops the monitor. Compare only fresh samples from the same process
and bearer.

The fields `context_result` and `qos_result` describe each reader's last
result. A value of 0 means no response yet, 1 valid, 2 explicitly
unsupported, 3 timed out, 4 another error and 5 malformed. A bare
error can occur when no secondary context exists. Each sample contains
only flags, counters and result classes.

## USIM access for the native IMS client

This fork includes the proposed [ModemManager UICC API](https://gitlab.freedesktop.org/mobile-broadband/ModemManager/-/merge_requests/1537).
The current `Sim.Uicc` interface identifies the subscription. An empty
AID selects the USIM from EF.DIR. The MediaTek SoC backend uses the
active slot's primary port for `+CCHO`, `+CGLA` and `+CCHC`. An
uncertain open or close blocks new channels on that SIM.

UICC access allows arbitrary card commands. The separate
`org.freedesktop.ModemManager1.Uicc` PolicyKit action requires
administrative access. The desktop rule does not grant it. Only the
opening D-Bus connection can exchange APDUs or close that channel.
The [IMS client](../imsd-volla/README.md) runs as root and implements
the USIM probe, authentication and response handling itself.
