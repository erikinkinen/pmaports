# Shared Volla kernel

`linux-volla` builds one ARM64 Image, a matching module tree and seven
MediaTek board DTBs with full Clang LTO. Each device package selects its
DTB through `deviceinfo_dtb` and installs `/boot/extlinux/extlinux.conf`.

## Boot layout

Install the board-specific U-Boot payload from `u-boot-volla` in an
Android boot image wrapped for the device's stock firmware. LK loads
that image from the boot partition. U-Boot then reads the following
files from a single ext4 filesystem on userdata.

- `/boot/Image`
- `/boot/initramfs`
- `/boot/dtbs/mediatek/<board>.dtb`

Keep the stock firmware DTB and DTBO separate from the Linux device
tree. Kernel and initramfs updates replace files in userdata and leave
the installed bootloader intact.

Keep network block device support modular. The postmarketOS netboot hook
loads `nbd` on demand. A built-in driver creates `/dev/nbd0` even on a
local boot, which usb-signaller 0.4.3 interprets as an active network root
and reports to the desktop as netboot mode.

## Firmware memory reservations

Boot the matching U-Boot payload through stock LK before switching to
these DTBs. They describe the secure monitor and regions used by Linux
drivers. U-Boot supplies the remaining firmware reservations and the RAM
banks from LK at boot. An older loader can leave firmware memory exposed
to the kernel allocator.

Installing `u-boot-volla` stages the files under `/usr/share/u-boot`.
It does not replace the boot image. Test the new loader with the previous
DTB first and keep the previous boot image and full DTB together for
recovery. Direct BL33 entry on Ansuz lacks the LK handoff and still
requires a DTB with all firmware reservations.

## Kernel size

On Mimameid the Image starts at 0x46000000. Its memory footprint must
fit below the LK device tree at 0x4bc80000 (92.5 MiB available).

Keep the reduced debug information setting and leave BTF disabled until
the Ansuz load addresses have been reviewed. The 7.4-rc7 Image ends at
0x44770000 (exclusive) after relocation, leaving 8.6 MiB before the
initramfs at 0x45000000. Running pahole on that build produced about
10.1 MiB of BTF data. Check the relocated Image size on all seven boards
before enabling the distribution's DWARF5 and BTF configuration.

## Upgrading from a per-SoC kernel

The shared kernel provides and replaces the previous MediaTek package
names for Volla upgrades. Install only one kernel flavour at a time.
When upgrading a development APK installed by path, replace any
checksum-pinned world entry with its package name in the same transaction.

## Local development

The APKBUILDs pin public source archives. To build local checkouts with
Nura pmbootstrap, run the following from the pmaports repository with
Linux and U-Boot checked out in sibling directories.

```sh
pmbootstrap build --force --src ../u-boot u-boot-volla
pmbootstrap build --force --src ../linux linux-volla
```

The package checks the configuration embedded in the compiled Image.
Keep temporary non-LTO debug configurations in a separate build directory.
