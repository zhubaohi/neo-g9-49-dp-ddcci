# 49" Samsung Odyssey Neo G9 — DisplayPort DDC/CI Firmware Patch

A **1-byte firmware patch** for the **49-inch Samsung Odyssey Neo G9 (`LS49AG95xN`)** running firmware **`M-A9549GGPA-1015.0`** that enables **DDC/CI control over DisplayPort** (brightness, contrast, input switching, etc.) alongside HDMI.

> **COMPATIBILITY WARNING — READ FIRST**
> - This patch is **ONLY** for the **49-inch Samsung Odyssey Neo G9 (`LS49AG950N` / `LS49AG952N` / `LS49AG954N`)** using firmware **`M-A9549GGPA-1015.0`**.
> - **Do NOT** use this on the 57" Neo G9 (`G95NC`), OLED G9 (`G93SC`/`G95SC`), CRG9, or the original non-Neo G9 (`C49G9xT`).
> - Flashing modified firmware is done **at your own risk**. See [Recovery & Safety Notes](#recovery--safety-notes) before flashing.

---

## Why DisplayPort DDC/CI Was Disabled (Root Cause)

Samsung's Neo G9 runs on a Novatek **NT68500** scaler SoC (`Leon2M` SPARC V8 main CPU + `STBC` 8051 I2C/DDC coprocessor). Inside the stock firmware:

- The `STBC` 8051 already enables all 8 DDC/I2C interrupts and contains full RX/TX handlers for **Channel 1 (DP1)**, **Channel 4 (HDMI2)**, and **Channel 6 (HDMI1)**.
- The `Leon2M` `DDCCi_Handler` (`0x00bdd4`) is already channel-agnostic and replies on whichever DDC channel received the packet.
- **However**, during boot DDC initialization (`Leon2M` VA `0x0a152c` / file offset `0x0cc48c`), Samsung loads the channel bitmask `0x50`:
  ```text
  0x50 = 0b0101_0000 -> Bit 6 (HDMI1) + Bit 4 (HDMI2) ONLY
  ```
  A loop over channels `0..7` enables DDC/CI slave address `0x6e` for set bits and **explicitly disables** cleared bits — turning off **Bit 1 (`0x02` = Channel 1 / DP1)**.

### The 1-Byte Fix

| Item | Stock (`1015.0[4063]`) | Patched (`0000.0[4065]`) |
| --- | --- | --- |
| File offset | `0x0cc48f` (in Chunk 5, `Leon2M` VA `0x0a152c`) | `0x0cc48f` |
| SPARC instruction | `a2 10 20 50` (`mov 0x50, %l1`) | `a2 10 20 52` (`mov 0x52, %l1`) |
| Enabled DDC channels | HDMI1 (`0x40`) + HDMI2 (`0x10`) | **DP1 (`0x02`)** + HDMI1 (`0x40`) + HDMI2 (`0x10`) |
| Whole-file 16-bit sum | `0x4063` | `0x4065` |

### Why the Filename Uses `0000.0` and `[4065]`
- **`0000.0`**: The updater (`Leon2M 0x0d3ed8`) rejects flashing `1015.0` onto a monitor already running `1015.0`, whereas version **`0000.0`** (`0x0d4240..0x0d42dc`) forces acceptance regardless of installed version. The internal version string (`M-A9549GGPA-1015.0` at `0x6a2a18`) stays `1015.0`, so you can still roll back cleanly or install future Samsung updates.
- **`[4065]`**: The USB updater checks the whole-file 16-bit byte sum (`sum(data) & 0xFFFF = 0x4065`) against the 4 uppercase hex digits in brackets before flashing.
- *Note:* The Service Menu's `Checksum :` field prints a static value (`4063`) stored separately at `0x030f77`, so it will continue displaying `4063` after flashing.

---

## Option 1: Patch Official Firmware Yourself (Recommended)

Requires Python 3 (standard library only — zero external dependencies).

1. Download official firmware **`M-A9549GGPA.zip`** (`1015.0`) from Samsung's support page for the 49" Odyssey Neo G9.
2. Run [`patch_firmware.py`](patch_firmware.py):
   ```bash
   python patch_firmware.py path/to/M-A9549GGPA.zip
   ```
   *(You can also pass an extracted `M-A9549GGPA-1015.0[4063].img` directly.)*
3. The script verifies the stock SHA-256 (`afbfdde1a39b894ec2f0807a204518e474a67aa4e8a3be326dd6416d066787e1`), writes `patched_fw/M-A9549GGPA-0000.0[4065].img`, and writes an unmodified stock rollback image to `patched_fw/stock_rollback/M-A9549GGPA-0000.0[4063].img`.

## Option 2: Download Pre-Patched Firmware

Download `M-A9549GGPA-0000.0_4065_DP_DDCCI.zip` from the [Releases](../../releases) page and extract `M-A9549GGPA-0000.0[4065].img` *(packaged in a `.zip` so GitHub preserves the `[4065]` brackets required by Samsung's updater)*.

Verify the extracted `.img` before flashing:

- **Extracted filename:** `M-A9549GGPA-0000.0[4065].img`
- **Size:** `7,878,784` bytes
- **SHA-256:** `70b3e49b45a9c6f9cf300834d4abe50454a7baefaf653f1bb206266f7dd4cd53`

---

## Flashing Instructions

1. Format a reliable USB flash drive as **FAT32** (MBR).
2. Copy **only** `M-A9549GGPA-0000.0[4065].img` to the **root directory** of the USB drive.
   - Keep the exact uppercase filename (`[4065]`; the updater rejects lowercase hex).
3. Safely eject the USB drive and plug it into the Neo G9 **Service USB** port.
4. Open the monitor OSD → **Support** → **Software Update** and confirm.
5. **Do not disconnect power or the USB drive** until the monitor completes the update and reboots on its own.

---

## Recommended DDC/CI Tools

Tested working over DisplayPort (`brightness` / `contrast` confirmed on 49" Neo G9 running `1015.0` + this patch):

- **[ControlMyMonitor (NirSoft)](https://www.nirsoft.net/utils/control_my_monitor.html)** — Best tool for inspecting and testing all VCP codes (GUI + CLI).
- **[Twinkle Tray](https://twinkletray.com/)** / **[Monitorian](https://github.com/emoacht/Monitorian)** — Lightweight Windows tray utilities for daily brightness/contrast/hotkeys.
- **[winddcutil](https://github.com/scottaxcell/winddcutil)** (Windows) / **`ddcutil`** (Linux) / **BetterDisplay** or **`m1ddc`** (macOS) — CLI control and scripting.

Useful VCP codes advertised by the firmware (`Leon2M 0x0f9888`):
- `0x10` Brightness, `0x12` Contrast, `0x14` Color Preset, `0x16`/`0x18`/`0x1A` RGB Gain
- `0x60` Input Source, `0x62` Volume, `0x8D` Mute, `0xD6` Power Mode, `0xDC` Picture Mode

---

## Recovery & Safety Notes

1. **Pre-flash RAM validation:** Both the USB ISP controller and `Leon2M` verify the whole-file 16-bit checksum and header in RAM **before** erasing SPI flash. A corrupted file or read error aborts safely without writing flash.
2. **Stock Rollback (monitor still boots):** Copy `M-A9549GGPA-0000.0[4063].img` (unmodified `1015.0` renamed to `0000.0`) alone onto the FAT32 USB drive and flash via **OSD → Support → Software Update**.
3. **Entering the Service Menu:** Set **Brightness = `0`** and **Contrast = `0`** in the OSD Picture menu; with the OSD open, **press and hold the Jog/Menu center button for ~5 seconds**. Inside you will find `F/W update`, `Factory RST`, and `Debug :` UART routing.
4. **No A/B dual-bank fallback:** The NT68500 8 MB SPI NOR flash layout (`Chunk 13`) is single-bank (`0x000000..0x7de228`). Loss of power mid-write will require opening the rear cover and programming the SOIC-8 SPI flash chip directly with an external programmer (e.g., 3.3V CH341A / XGecu / `flashrom`), preserving the upper NVRAM/calibration area (`0x7e0000..0x7fffff`).

---

## License

`patch_firmware.py` and documentation in this repository are released under the [MIT License](LICENSE). Original Samsung firmware images remain the property of Samsung Electronics Co., Ltd.
