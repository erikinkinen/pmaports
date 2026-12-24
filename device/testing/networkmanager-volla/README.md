# Shared Volla NetworkManager

The [fork](https://github.com/erikinkinen/NetworkManager) tracks upstream
`main` through a pinned commit. The current base is `3f17e8ad6` from
22 December 2026. Its upstream version is `1.59.3-dev`. The package uses
`1.59.3_pre20261222` so a final 1.59.3 sorts later. Keep the upstream
plugin directory name when updating the package.

Two WWAN changes allow other clients to share a modem with NetworkManager.

* Keep the path and D-Bus owner of the bearer returned by Simple.Connect.
  Release just that bearer, including after a cancelled activation. A
  missing path or a change of ModemManager owner never triggers a global
  disconnect.
* Look up the operator's APN in either REGISTERED or CONNECTED state.
  An independent IMS connection can keep a registered modem in CONNECTED
  before the first Internet activation.

The forwarding fix from the distribution recipe is already in this base.
The package follows the systemd NetworkManager split. Install the daemon,
libnm and device plugins together. The WWAN subpackage provides
`networkmanager-wwan-scoped-disconnect=1` for boards needing that behavior.
No Plasma modifications are required by the plugin.

Before publishing a pinned revision, run `SRCDEST=/path/to/cache_distfiles
./export-source` from this directory with the matching NetworkManager
checkout beside aports. The helper verifies the archive against APKBUILD.
