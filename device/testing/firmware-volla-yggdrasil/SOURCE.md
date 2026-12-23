# Original Volla Phone connectivity, speech and camera firmware

The following connectivity and speech files come from the original Volla Phone Android 9 vendor
partition. The connectivity files are unmodified. The modules load
them from the root filesystem under `mediatek/mt6763`.

| Path below vendor/firmware | SHA-256 |
| --- | --- |
| `ROMv2_lm_patch_1_0_hdr.bin` | `35a18cb81d7e104da73e7ab6ecf66276ab713390af9f79a841afa79588061d37` |
| `ROMv2_lm_patch_1_1_hdr.bin` | `bb3a42e559cfa4dbb44929f5d73207f7346244dd653912f7811e0c1463c6a2e1` |
| `WIFI_RAM_CODE_6755` | `b6ae8330d6247c6aa725ee3134782be596e30bcd26d07705193b3e9e5e8cbb42` |
| `mt6627_fm_v1_patch.bin` | `ba35c74d26660729caf83b41a567e700f633b6c99384dfa6cbb3c17ceb767e26` |
| `mt6627_fm_v1_coeff.bin` | `d32f4a16b35f950ed1a57f2ae88f77ac4b5674d5c4210b65f6fe7912901fd8db` |

The MT6627 FM receiver uses the v1 DSP patch and coefficient table
together. The driver checks the analog die and ROM revision before
transferring either image. Both files are common to the stock vendor
image and contain no per-unit calibration.

The GPS receiver uses the unmodified 61,448-byte MT6763_DSP_0062_0160
image inside the stock vendor library /lib/libmnl.so. The library's
SHA-256 is b2168abfbde559c1cea6a8a1b8ddb08a762bbd3e34dd66f9b42e5c29dd37d475.
Extract the range starting at byte offset 0x247dce, including its
eight-byte header, using the OpenGPS-MTK extractor opengps/mtkboot.py.
The resulting mt6763_gps.bin has SHA-256
8ac4e86b1deb031c74e3bc71b292b2146a24982bd5e408f5ca119baf32628df1.
Only the receiver executes this firmware. The package excludes the
Android host library, location data and per-device calibration.

`mt6293-speech-v3.bin` contains the vendor's Gen93 v2 speech parameters from
`vendor/etc/audio_param/`. The profile compiler in `tools/mt6293-speech.py`
reads AudioParamOptions and the Speech, SpeechDMNR, SpeechGeneral,
SpeechMagiClarity, SpeechVol, SpeechNetwork, VolumeGainMapUL and
VolumeGainMap parameter trees. The SPH3 container preserves the signed
analog gain and digital attenuation for all three routes at two rates
and seven levels. Its SHA-256 is
`96eaec5b9f00a5bbee50c66271280a1dccb0a42afb4cf08115bbc16a6d38321a`.

Older kernels use `mt6293-speech.bin` with the original SPH2 two-step
analog selector. Its SHA-256 is
`e7099bb8270d47f3ee960a2912a91f74797e5d1ef80c058d802ad29060826137`.

Keep the phone's unique `WIFI` and `BT_Addr` records out of this package.
U-Boot reads them from that phone's own nvdata partition and passes the
WLAN calibration and Bluetooth address through read-only NVMEM cells.

## Samsung S5K3P9 front sensor

`samsung/s5k3p9-3109.bin` is the sensor patch in the
[stock S5K3P9 initialization sequence](https://github.com/HelloVolla/android_kernel_volla_mt6763/blob/e14904901fe526651e09c85acee63401bc445024/drivers/misc/mediatek/imgsensor/src/mt6763/s5k3p9_mipi_raw/s5k3p9mipiraw_Sensor.c#L443).
Concatenate the 2,346 consecutive 16-bit values written to 0x6f12
after selecting bank 0x2000 and address 0x3f4c, most significant
byte first. The resulting 4,692 bytes have SHA-256
`d71b0cf9f69dc27ce3fc10c72d9a4cc57529e89596f38fdc661deecb1426e529`.
The patch runs on the sensor and contains no per-unit data.
