# Volla U-Boot

The main package contains the board-specific U-Boot payloads. The
`u-boot-volla-extlinux` subpackage provides `volla-extlinux` for use
while building the device APKs. Each device package owns the resulting
`/boot/extlinux/extlinux.conf` and selects its DTB through
`deviceinfo_dtb`.

The payloads read the live device tree passed by stock LK. They pass
its RAM banks and fixed firmware reservations to Linux. Preserve the
stock firmware wrapper and deploy the matching boot image before
switching to a Linux DTB that relies on this handoff. Installing the
package alone leaves the boot image unchanged.

The [shared kernel](../linux-volla/README.md) and initramfs live under
`/boot` on userdata. U-Boot resolves absolute paths from the root of
that filesystem. Keep the `/boot` prefix on the kernel, initramfs and
DTB paths when changing the menu. The generator runs only at build
time and does not read or merge any installed test or fallback entries.
