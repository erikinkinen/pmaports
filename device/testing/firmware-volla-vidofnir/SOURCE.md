# Vidofnir touchscreen firmware provenance

`vidofnir-icnl9911c.bin` is the 63,132-byte
`icnl9911c_driver_builtin_firmware` symbol from
`vendor_dlkm_a.img:/lib/modules/chipone-tddi.ko` in VollaOS 14
`volla-14.0-20250128-stable-BOOTSTRAP-vidofnir.zip`, published at
https://volla.tech/filedump/vollaos/volla-14.0-20250128-stable-BOOTSTRAP-vidofnir.zip.

The symbol is in section `.data` at offset `0x190`, size `63132`; the
section begins at ELF file offset `0x26b90`. Its SHA-256 is
`8db68412ba0430031e20eeacf852f4cffbf4b2730d39233723ad63ed64159d77`.
The blob is installed under the path requested by the Vidofnir device tree.
