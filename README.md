# 49" Samsung Odyssey Neo G9 — DisplayPort DDC/CI Firmware Patch

A minimal firmware patch for the **49-inch Samsung Odyssey Neo G9 (`LS49AG95xN`)** supporting official firmwares **`M-A9549GGPA-1005.0` through `1015.0`** that enables **DDC/CI control over DisplayPort** (brightness, contrast, input switching, etc.) alongside HDMI.

> **COMPATIBILITY WARNING — READ FIRST**
> - This patch is **ONLY** for the **49-inch Samsung Odyssey Neo G9 (`LS49AG950N` / `LS49AG952N` / `LS49AG954N` / `S49AG95x`)** using **`M-A9549GGPA`** firmware (`1005.0`–`1015.0`).
> - **Do NOT** flash this on the 57" Neo G9 (`G95NC`), OLED G9 (`G93SC`/`G95SC`), CRG9, or the original non-Neo G9 (`C49G9xT`).
> - Flashing modified firmware is done **at your own risk**. See [Recovery & Safety Notes](#recovery--safety-notes) before flashing.

---

## Hardware Testing & Supported Versions

**Manually tested and confirmed working on real 49" Odyssey Neo G9 hardware:**
- **`1007.3`** — flashed cleanly, DisplayPort DDC/CI confirmed working *(validates the `1005.0`–`1011.0` 5-byte / earlier `STBC` branch)*
- **`1013.0`** — flashed cleanly, DisplayPort DDC/CI confirmed working
- **`1015.0`** — flashed cleanly, DisplayPort DDC/CI confirmed working

*(Versions `1005.0`, `1006.1`, `1008.0`, and `1011.0` share the exact same bootloader, USB updater, `STBC` I2C1 handler, and DDC init loop as `1007.3` and are statically verified via SPARC V8 disassembly and container checksum checks, though not individually flashed on hardware.)*

| Version | Official Samsung Download (`downloadcenter.samsung.com`) | Stock `.img` SHA-256 | Patched Filename | Patched `.img` SHA-256 | Status |
| --- | --- | --- | --- | --- | --- |
| **1005.0** | [M-A9549GGPA-1005.0.zip](https://downloadcenter.samsung.com/content/FM/202107/20210722105954942/M-A9549GGPA-1005.0.zip) | `9b60a57dea504fb9e2b0b85e9b3919d0710cb0e9f2083b4b4413c7ec89061d72` | `M-A9549GGPA-0000.0[FF26].img` | `62e05ba5f8e1ddb6bf7a192c3866505d8429cde9e76b041bf8fff29ff468be09` | Statically verified |
| **1006.1** | [M-A9549GGPA-1006.1.zip](https://downloadcenter.samsung.com/content/FM/202108/20210830101514730/M-A9549GGPA-1006.1.zip) | `bede243ee5220b9e84605a6e50948de017abff6946e76daa273908cf825b88ee` | `M-A9549GGPA-0000.0[136E].img` | `0a1e7843130943770cecf55fe54e29f4f8a366ee7518f86967869c6389563c8a` | Statically verified |
| **1007.3** | [M-A9549GGPA-1007.3.zip](https://downloadcenter.samsung.com/content/FM/202110/20211005194625406/M-A9549GGPA-1007.3.zip) | `6de41a865b4854f5a80791784010eef924ff09efeded622cfb558456db87bbcb` | `M-A9549GGPA-0000.0[71CC].img` | `7e775a0844a18c7f439b13642c1f7f8c5bd3632c03c91ae9a3daf8ed7b636136` | **Manually tested** |
| **1008.0** | [M-A9549GGPA-1008.0..zip](https://downloadcenter.samsung.com/content/FM/202111/20211104110401151/M-A9549GGPA-1008.0..zip) *(Samsung URL typo)* | `d9be1f86f9b807de687db906a297f2fee664f370287e52aeb51849fc3ac4ca78` | `M-A9549GGPA-0000.0[19E4].img` | `05e050a800e3f76ff9c21bf69286c241e9d2cab1775e6977b741267a7fdfaa4a` | Statically verified |
| **1011.0** | [M-A9549GGPA-1011.0.zip](https://downloadcenter.samsung.com/content/FM/202203/20220331100522363/M-A9549GGPA-1011.0.zip) | `4f884a74e123fcd5d7729a35016276a6799b6ada5eb09024631041538421664d` | `M-A9549GGPA-0000.0[51E4].img` | `478a5497bb5e023e080fa6bebdd2b971a0eb60bfafe2195ded4d2dcb9ef0eee4` | Statically verified |
| **1013.0** | [M-A9549GGPA.zip (1013.0)](https://downloadcenter.samsung.com/content/FM/202308/20230807142928185/M-A9549GGPA.zip) | `47bde99c5847ff1ab320bb79bc70be08270be1a87f5868fa739543c062201573` | `M-A9549GGPA-0000.0[7C8F].img` | `4cd9c0d9bff61af55615f9ba24caf2c384dbcc952427b67edbf44b4b4654e37b` | **Manually tested** |
| **1015.0** | [M-A9549GGPA.zip (1015.0)](https://downloadcenter.samsung.com/content/FM/202310/20231017151416260/M-A9549GGPA.zip) | `afbfdde1a39b894ec2f0807a204518e474a67aa4e8a3be326dd6416d066787e1` | `M-A9549GGPA-0000.0[4065].img` | `70b3e49b45a9c6f9cf300834d4abe50454a7baefaf653f1bb206266f7dd4cd53` | **Manually tested** |

---

## Why DisplayPort DDC/CI Was Disabled (Root Cause)

Samsung's Neo G9 runs on a Novatek **NT68500** scaler SoC (`Leon2M` SPARC V8 main CPU + `STBC` 8051 I2C/DDC coprocessor). Inside the stock firmware:

- The `STBC` 8051 already enables all 8 DDC/I2C interrupts and contains full RX/TX handlers for **Channel 1 (DP1)**, **Channel 4 (HDMI2)**, and **Channel 6 (HDMI1)**.
- The `Leon2M` `DDCCi_Handler` is already channel-agnostic and replies on whichever DDC channel received the packet.
- **However**, during boot DDC initialization, Samsung loads the channel bitmask `0x50`:
  ```text
  0x50 = 0b0101_0000 -> Bit 6 (HDMI1) + Bit 4 (HDMI2) ONLY
  ```
  A loop over channels `0..7` enables DDC/CI slave address `0x6e` for set bits and **explicitly disables** cleared bits — turning off **Bit 1 (`0x02` = Channel 1 / DP1)**.

### What the Patch Changes
- **1-byte code change (`1013.0` & `1015.0` = 1 byte total):** Changes `a2 10 20 50` (`mov 0x50, %l1`) → `a2 10 20 52` (`mov 0x52, %l1`), enabling **DP1 (`0x02`)** alongside HDMI1 (`0x40`) and HDMI2 (`0x10`). Starting in `1013.0`, Chunks 5–8 (`Leon2M`) use `0xffffffff` sentinel header checksums, so only this 1 byte changes (`sum16` increases by `+2`).
- **Chunk 5–8 container checksums (`1005.0`–`1011.0` = 5 bytes total):** Still only 1 byte of code changes (`0x50 -> 0x52`), plus the 4 `NVTSC_IMG` container header checksums for Chunks 5–8 are incremented by `+2` to stay mathematically valid (`sum16` increases by `+10`). No other code, bootloader (`Chunk 0`), USB updater (`Chunk 2`), or partition table is modified.

### Why the Filename Uses `0000.0` and `[XXXX]`
- **`0000.0`**: The updater rejects flashing the same or an older version, whereas version **`0000.0`** forces acceptance regardless of installed version. The internal version string (`M-A9549GGPA-10xx.x`) stays intact, so you can still roll back cleanly or install future Samsung updates.
- **`[XXXX]`**: The USB updater checks the whole-file 16-bit byte sum (`sum(data) & 0xFFFF`) against the 4 uppercase hex digits in brackets before flashing.
- *Note:* The Service Menu's `Checksum :` field prints a static value stored separately at `+0x6017`, so it will continue displaying the stock checksum label after flashing.

---

## Option 1: Patch Official Firmware Yourself (Recommended)

Requires Python 3 (standard library only — zero external dependencies).

1. Download any official `M-A9549GGPA` `.zip` from Samsung using the table above.
2. Run [`patch_firmware.py`](patch_firmware.py):
   ```bash
   python patch_firmware.py path/to/M-A9549GGPA.zip
   ```
   *(Pass `--allow-unknown` only if trying an unlisted `M-A9549GGPA-*` build.)*
3. The script verifies the stock SHA-256 and `NVTSC_IMG` container, writes the patched `M-A9549GGPA-0000.0[XXXX].img` to `patched_fw/`, and writes an unmodified stock rollback image to `patched_fw/stock_rollback/`.

## Option 2: Download Pre-Patched Firmware

Download the `.zip` archive for your desired version from the [Releases](../../releases) page, extract the `.img` inside *(packaged in a `.zip` so GitHub preserves the `[XXXX]` brackets required by Samsung's updater)*, and verify the extracted `.img` SHA-256 against the table above before flashing.

---

## Flashing Instructions

1. Freshly quick-format a reliable USB flash drive as **FAT32** (MBR).
   - *Tip:* If swapping between firmware files, freshly quick-formatting the drive avoids leftover deleted directory entries that can sometimes make the monitor's USB controller reject the stick.
2. Copy **only** the single extracted `M-A9549GGPA-0000.0[XXXX].img` file to the **root directory** of the USB drive (keep the exact uppercase brackets).
3. Safely eject the USB drive and plug it into the Neo G9 **Service USB** port.
4. Open the monitor OSD → **Support** → **Software Update** and confirm.
   - *Tip:* If the monitor reports *"Cannot find USB device"*, unplug any PC USB-B upstream cable and power-cycle the monitor (unplug power for ~10 seconds) to reset its internal USB controller.
5. **Do not disconnect power or the USB drive** until the monitor finishes updating and reboots automatically.

---

## Recovery & Safety Notes

1. **Pre-flash RAM validation:** Both the USB ISP controller and `Leon2M` verify the whole-file 16-bit checksum and header in RAM **before** erasing SPI flash. A corrupted file or read error aborts safely without writing flash.
2. **Stock Rollback (monitor still boots):** Flash the unmodified stock firmware image renamed to `M-A9549GGPA-0000.0[<STOCK_SUM16>].img` (generated automatically in `stock_rollback/` by `patch_firmware.py`) via **OSD → Support → Software Update**.
3. **Entering the Service Menu:** Set **Brightness = `0`** and **Contrast = `0`** in the OSD Picture menu; with the OSD open, **press and hold the Jog/Menu center button for ~5 seconds**. Inside you will find `F/W update`, `Factory RST`, and `Debug :` UART routing.
4. **No A/B dual-bank fallback:** The NT68500 8 MB SPI NOR flash layout (`Chunk 13`) is single-bank. Loss of power mid-write will require opening the rear cover and programming the SOIC-8 SPI flash chip directly with an external programmer (e.g., 3.3V CH341A / XGecu / `flashrom`), preserving the upper NVRAM/calibration area (`0x7e0000..0x7fffff`).

---

## License

`patch_firmware.py` and documentation in this repository are released under the [MIT License](LICENSE). Original Samsung firmware images remain the property of Samsung Electronics Co., Ltd.
