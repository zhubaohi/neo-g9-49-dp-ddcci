#!/usr/bin/env python3
"""Zero-dependency patcher to enable DisplayPort DDC/CI on the 49-inch Samsung Odyssey Neo G9.

Target hardware & firmware ONLY:
  - Monitor : 49" Samsung Odyssey Neo G9 (LS49AG95xN)
  - Firmware: M-A9549GGPA-1015.0 (M-A9549GGPA.zip / M-A9549GGPA-1015.0[4063].img)

Do NOT run or flash this on any other monitor (57" Neo G9, OLED G9, CRG9, or non-Neo G9)
or any other firmware version.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys
import zipfile

EXPECTED_SIZE = 7_878_784  # 0x783880
EXPECTED_STOCK_SHA256 = "afbfdde1a39b894ec2f0807a204518e474a67aa4e8a3be326dd6416d066787e1"
EXPECTED_STOCK_SUM16 = 0x4063

EXPECTED_MOD_SHA256 = "70b3e49b45a9c6f9cf300834d4abe50454a7baefaf653f1bb206266f7dd4cd53"
EXPECTED_MOD_SUM16 = 0x4065

PATCH_WORD_OFFSET = 0x0CC48C  # Leon2M VA 0x0a152c
PATCH_BYTE_OFFSET = 0x0CC48F  # LSB of `mov 0x50, %l1` (a2 10 20 50)
EXPECTED_ORIG_WORD = bytes.fromhex("a2102050")
EXPECTED_MOD_WORD = bytes.fromhex("a2102052")

CHK_HEADER_OFFSET = 0x030F60
EXPECTED_CHK_HEADER = bytes.fromhex("aa55faed43484bff")

MODIFIED_FILENAME = "M-A9549GGPA-0000.0[4065].img"
ROLLBACK_FILENAME = "M-A9549GGPA-0000.0[4063].img"


def load_input_image(input_path: str) -> bytes:
    """Load the raw .img payload from either a .zip archive or a .img file."""
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if zipfile.is_zipfile(input_path):
        with zipfile.ZipFile(input_path, "r") as zf:
            img_members = [m for m in zf.namelist() if m.lower().endswith(".img")]
            if not img_members:
                raise ValueError(f"No .img file found inside zip archive: {input_path}")
            preferred = [m for m in img_members if "M-A9549GGPA" in m]
            member = preferred[0] if preferred else img_members[0]
            print(f"Reading '{member}' from archive: {input_path}")
            return zf.read(member)

    print(f"Reading raw firmware image: {input_path}")
    with open(input_path, "rb") as f:
        return f.read()


def verify_nvtsc_container(img: bytes) -> None:
    """Validate the 14-chunk NVTSC_IMG container and embedded CHK release header."""
    if img[:10] != b"\x7fNVTSC_IMG":
        raise ValueError("Invalid firmware magic (expected NVTSC_IMG container).")

    off = 0x20
    found_patch_chunk = False
    for idx in range(14):
        hdr = img[off : off + 0x20]
        if len(hdr) != 0x20:
            raise ValueError(f"Truncated chunk header at chunk {idx}.")
        _flash_addr, size, csum, _flags = struct.unpack(">IIII", hdr[:16])
        p_start = off + 0x20
        p_end = p_start + size
        if p_end > len(img):
            raise ValueError(f"Chunk {idx} extends past end of image.")

        if p_start <= PATCH_BYTE_OFFSET < p_end:
            found_patch_chunk = True
            if idx != 5:
                raise ValueError(f"Expected patch offset in Chunk 5, found in Chunk {idx}.")
            if csum != 0xFFFFFFFF:
                raise ValueError(
                    f"Expected Chunk 5 checksum sentinel 0xffffffff, got 0x{csum:08x}."
                )

        if csum != 0xFFFFFFFF:
            calc = sum(img[p_start:p_end]) & 0xFFFF
            if calc != csum:
                raise ValueError(
                    f"Chunk {idx} checksum mismatch: calculated 0x{calc:04X}, header 0x{csum:04X}."
                )
        off = p_end

    if off != len(img):
        raise ValueError(f"Chunk chain ended at 0x{off:x}, expected 0x{len(img):x}.")
    if not found_patch_chunk:
        raise ValueError("Patch offset did not fall inside any NVTSC_IMG chunk.")

    chk_hdr = img[CHK_HEADER_OFFSET : CHK_HEADER_OFFSET + 8]
    if chk_hdr != EXPECTED_CHK_HEADER:
        raise ValueError(f"Unexpected CHK header at 0x{CHK_HEADER_OFFSET:06x}: {chk_hdr.hex()}")


def patch_firmware(input_path: str, output_dir: str, write_rollback: bool) -> None:
    """Verify stock M-A9549GGPA-1015.0 image, apply 1-byte DP DDC/CI patch, and verify output."""
    stock = load_input_image(input_path)

    if len(stock) != EXPECTED_SIZE:
        raise ValueError(
            f"Unexpected file size {len(stock):,} bytes (expected {EXPECTED_SIZE:,}). "
            "Only 49\" Neo G9 firmware M-A9549GGPA-1015.0 is supported."
        )

    stock_sha256 = hashlib.sha256(stock).hexdigest()
    if stock_sha256 != EXPECTED_STOCK_SHA256:
        raise ValueError(
            f"SHA-256 mismatch!\n"
            f"  Got     : {stock_sha256}\n"
            f"  Expected: {EXPECTED_STOCK_SHA256}\n"
            "Refusing to patch: input is not the verified 49\" Neo G9 M-A9549GGPA-1015.0 image."
        )

    stock_sum16 = sum(stock) & 0xFFFF
    if stock_sum16 != EXPECTED_STOCK_SUM16:
        raise ValueError(
            f"Stock 16-bit checksum mismatch: 0x{stock_sum16:04X} != 0x{EXPECTED_STOCK_SUM16:04X}"
        )

    verify_nvtsc_container(stock)

    orig_word = stock[PATCH_WORD_OFFSET : PATCH_WORD_OFFSET + 4]
    if orig_word != EXPECTED_ORIG_WORD:
        raise ValueError(
            f"Unexpected instruction at 0x{PATCH_WORD_OFFSET:06x}: "
            f"{orig_word.hex()} (expected {EXPECTED_ORIG_WORD.hex()})."
        )

    buf = bytearray(stock)
    buf[PATCH_BYTE_OFFSET] = 0x52  # mov 0x50, %l1 -> mov 0x52, %l1 (adds bit 1 = DP1)
    modified = bytes(buf)

    mod_word = modified[PATCH_WORD_OFFSET : PATCH_WORD_OFFSET + 4]
    if mod_word != EXPECTED_MOD_WORD:
        raise AssertionError("Patched instruction word check failed.")

    diffs = [(i, a, b) for i, (a, b) in enumerate(zip(stock, modified)) if a != b]
    if diffs != [(PATCH_BYTE_OFFSET, 0x50, 0x52)]:
        raise AssertionError(f"Unexpected diff after patching: {diffs}")

    verify_nvtsc_container(modified)

    mod_sum16 = sum(modified) & 0xFFFF
    mod_sha256 = hashlib.sha256(modified).hexdigest()
    if mod_sum16 != EXPECTED_MOD_SUM16:
        raise AssertionError(f"Patched sum16 mismatch: 0x{mod_sum16:04X}")
    if mod_sha256 != EXPECTED_MOD_SHA256:
        raise AssertionError(f"Patched SHA-256 mismatch: {mod_sha256}")

    os.makedirs(output_dir, exist_ok=True)
    mod_out = os.path.join(output_dir, MODIFIED_FILENAME)
    with open(mod_out, "wb") as f:
        f.write(modified)

    rollback_out = None
    if write_rollback:
        rb_dir = os.path.join(output_dir, "stock_rollback")
        os.makedirs(rb_dir, exist_ok=True)
        rollback_out = os.path.join(rb_dir, ROLLBACK_FILENAME)
        with open(rollback_out, "wb") as f:
            f.write(stock)

    print()
    print("=== Patch Successful ===")
    print(f"Modified image : {mod_out}")
    print(f"  Size         : {len(modified):,} bytes")
    print(f"  Sum16        : 0x{mod_sum16:04X}")
    print(f"  SHA-256      : {mod_sha256}")
    print(f"  Change       : offset 0x{PATCH_BYTE_OFFSET:06x}: 0x50 -> 0x52 (mov 0x50, %l1 -> mov 0x52, %l1)")
    if rollback_out:
        print(f"Stock rollback : {rollback_out}")
        print(f"  Sum16        : 0x{stock_sum16:04X}")
        print(f"  SHA-256      : {stock_sha256}")
    print()
    print("Next steps:")
    print(f"  1. Format a reliable USB flash drive as FAT32.")
    print(f"  2. Copy ONLY '{MODIFIED_FILENAME}' to the root directory (keep uppercase '[4065]').")
    print("  3. Plug it into the 49\" Neo G9 Service USB port.")
    print("  4. On the monitor: OSD -> Support -> Software Update.")
    print("  5. Do NOT cut power during flashing.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Patch 49\" Samsung Odyssey Neo G9 firmware M-A9549GGPA-1015.0 "
            "to enable DDC/CI over DisplayPort."
        )
    )
    parser.add_argument(
        "input_file",
        help="Path to official Samsung M-A9549GGPA.zip or M-A9549GGPA-1015.0[4063].img",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        default="patched_fw",
        help="Directory to write patched image (default: ./patched_fw)",
    )
    parser.add_argument(
        "--no-rollback",
        action="store_true",
        help="Skip writing stock_rollback/M-A9549GGPA-0000.0[4063].img",
    )
    args = parser.parse_args()

    try:
        patch_firmware(args.input_file, args.output_dir, write_rollback=not args.no_rollback)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
