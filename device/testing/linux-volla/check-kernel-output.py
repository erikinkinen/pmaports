#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check Volla hardware support in the configuration embedded in the Image."""
import sys
import zlib
from pathlib import Path


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: check-kernel-output.py UNCOMPRESSED_IMAGE")
    image = Path(sys.argv[1]).read_bytes()
    marker = b"IKCFG_ST\x1f\x8b\x08"
    configurations = []
    position = 0
    while (position := image.find(marker, position)) != -1:
        start = position + len(b"IKCFG_ST")
        position = start
        stream = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            config = stream.decompress(image[start:], 4 * 1024 * 1024)
        except zlib.error:
            continue
        if stream.eof and stream.unused_data.startswith(b"IKCFG_ED"):
            configurations.append(config)
    if len(configurations) != 1:
        raise SystemExit("Image must contain exactly one valid embedded kernel configuration")
    required = (b"CONFIG_MTK_MT6763_SLEEP=y", b"CONFIG_MTK_MT6768_SLEEP=y",
                b"CONFIG_TOUCHSCREEN_EDT_FT5X06=y",
                b"CONFIG_TOUCHSCREEN_OMNIVISION_TCM=y",
                b"CONFIG_DRM_PANEL_HIMAX_HX8394=y",
                b"CONFIG_DRM_PANEL_SYNAPTICS_TD4321=y", b"CONFIG_LTO_CLANG_FULL=y",
                b"CONFIG_MTK_MT6763_CCCI=y", b"CONFIG_MTK_MT6763_MD1=m",
                b"CONFIG_ARM_MT6763_DVFSRC=y", b"CONFIG_WWAN=y",
                b"CONFIG_XFRM_USER=y", b"CONFIG_NFT_QUOTA=y",
                b"CONFIG_SND_SOC_MT6763_MT6356=y", b"CONFIG_SND_SOC_AW8738=y",
                b"CONFIG_MTK_MT6763_CONSYS=m", b"CONFIG_MT6763_WLAN=m",
                b"CONFIG_BT_MT6763=m", b"CONFIG_GNSS=y", b"CONFIG_GNSS_MT6763=m",
                b"CONFIG_MEDIA_RADIO_SUPPORT=y", b"CONFIG_RADIO_ADAPTERS=y",
                b"CONFIG_RADIO_MT6763=m",
                b"CONFIG_SPI_MT65XX=y", b"CONFIG_FOCALTECH_FT9362=m",
                b"CONFIG_V2000=y", b"CONFIG_STK3332=y",
                b"CONFIG_AF9133=y", b"CONFIG_BMI160_I2C=y",
                b"CONFIG_REGULATOR_MT6356=y", b"CONFIG_INPUT_REGULATOR_HAPTIC=y",
                b"CONFIG_COMMON_CLK_MT6763=y", b"CONFIG_COMMON_CLK_MT6768=y",
                b"CONFIG_COMMON_CLK_MT6789=y", b"CONFIG_COMMON_CLK_MT6878=y",
                b"CONFIG_PINCTRL_MT6763=y", b"CONFIG_PINCTRL_MT6768=y",
                b"CONFIG_PINCTRL_MT6789=y", b"CONFIG_PINCTRL_MT6878=y",
                b"CONFIG_USB_MUSB_MEDIATEK=y", b"CONFIG_USB_MTU3=y",
                b"CONFIG_PHY_MTK_TPHY=y", b"CONFIG_PHY_MTK_XSPHY=y",
                b"CONFIG_USB_CONFIGFS_NCM=y", b"CONFIG_MMC_MTK=y",
                b"CONFIG_BLK_DEV_NBD=m",
                b"CONFIG_CC_OPTIMIZE_FOR_PERFORMANCE=y",
                b"CONFIG_POWER_RESET_MT6358=y")
    for option in required:
        if option not in configurations[0].splitlines():
            raise SystemExit(f"Image is missing {option.decode()}")
    for option in (b"CONFIG_DRM_VGEM=y", b"CONFIG_REGULATOR_DEBUG=y",
                   b"CONFIG_PROVE_LOCKING=y", b"CONFIG_DEBUG_ATOMIC_SLEEP=y"):
        if option in configurations[0].splitlines():
            raise SystemExit(f"Production Image must not enable {option.decode()}")
    for compatible in (b"mediatek,mt6763-smp-v2\0", b"focaltech,ft5456\0",
                       b"sensortek,v2000\0", b"sensortek,stk3332\0",
                       b"voltafield,af9133\0", b"regulator-haptic\0",
                       b"volla,yggdrasilx-panel\0"):
        if compatible not in image:
            raise SystemExit(f"Image is missing driver match {compatible!r}")
    print("Compiled shared Volla kernel configuration and driver matches verified")


if __name__ == "__main__":
    main()
