#!/usr/bin/env python3
"""Zero-dependency patcher to enable DisplayPort DDC/CI on the 49-inch Samsung Odyssey Neo G9.

Target hardware ONLY:
  - Monitor : 49" Samsung Odyssey Neo G9 (LS49AG95xN)
  - Firmware: M-A9549GGPA-1005.0 through M-A9549GGPA-1015.0

Do NOT run or flash this on any other monitor (57" Neo G9, OLED G9, CRG9, or non-Neo G9).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import struct
import sys
import zipfile

# Verified stock SHA-256 -> metadata for 49" Odyssey Neo G9 firmwares.
KNOWN_VERSIONS = {
    "9b60a57dea504fb9e2b0b85e9b3919d0710cb0e9f2083b4b4413c7ec89061d72": {
        "version": "1005.0",
        "size": 7_638_080,
        "stock_sum16": 0xFF1C,
        "patch_byte_offset": 0x0FB43F,
        "va": 0x0D053C,
        "expected_mod_sum16": 0xFF26,
    },
    "bede243ee5220b9e84605a6e50948de017abff6946e76daa273908cf825b88ee": {
        "version": "1006.1",
        "size": 7_638_880,
        "stock_sum16": 0x1364,
        "patch_byte_offset": 0x0FB547,
        "va": 0x0D0644,
        "expected_mod_sum16": 0x136E,
    },
    "6de41a865b4854f5a80791784010eef924ff09efeded622cfb558456db87bbcb": {
        "version": "1007.3",
        "size": 7_681_824,
        "stock_sum16": 0x71C2,
        "patch_byte_offset": 0x0FC883,
        "va": 0x0D1980,
        "expected_mod_sum16": 0x71CC,
    },
    "d9be1f86f9b807de687db906a297f2fee664f370287e52aeb51849fc3ac4ca78": {
        "version": "1008.0",
        "size": 7_683_488,
        "stock_sum16": 0x19DA,
        "patch_byte_offset": 0x0FC8EB,
        "va": 0x0D19E8,
        "expected_mod_sum16": 0x19E4,
    },
    "4f884a74e123fcd5d7729a35016276a6799b6ada5eb09024631041538421664d": {
        "version": "1011.0",
        "size": 7_862_176,
        "stock_sum16": 0x51DA,
        "patch_byte_offset": 0x0FCE4B,
        "va": 0x0D1F28,
        "expected_mod_sum16": 0x51E4,
    },
    "47bde99c5847ff1ab320bb79bc70be08270be1a87f5868fa739543c062201573": {
        "version": "1013.0",
        "size": 7_878_304,
        "stock_sum16": 0x7C8D,
        "patch_byte_offset": 0x0CC353,
        "va": 0x0A1410,
        "expected_mod_sum16": 0x7C8F,
    },
    "afbfdde1a39b894ec2f0807a204518e474a67aa4e8a3be326dd6416d066787e1": {
        "version": "1015.0",
        "size": 7_878_784,
        "stock_sum16": 0x4063,
        "patch_byte_offset": 0x0CC48F,
        "va": 0x0A152C,
        "expected_mod_sum16": 0x4065,
    },
}

# SPARC V8 big-endian instruction signature around `mov 0x50, %l1` (a2102050)
PREFIX_SIG = bytes.fromhex("96102000b010200082102000a210205010800008a0102001")
TAIL_SIG = bytes.fromhex("912c00019a100008833c4001900a20ff8088600112bffff59210206e")
EXPECTED_CHK_HEADER = bytes.fromhex("aa55faed43484bff")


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


def parse_nvtsc_chunks(img: bytes) -> list[dict]:
    """Parse and validate the 14-chunk NVTSC_IMG container."""
    if img[:10] != b"\x7fNVTSC_IMG":
        raise ValueError("Invalid firmware magic (expected NVTSC_IMG container).")

    off = 0x20
    chunks: list[dict] = []
    for idx in range(14):
        hdr = img[off : off + 0x20]
        if len(hdr) != 0x20:
            raise ValueError(f"Truncated chunk header at chunk {idx}.")
        flash_addr, size, csum, flags = struct.unpack(">IIII", hdr[:16])
        p_start = off + 0x20
        p_end = p_start + size
        if p_end > len(img):
            raise ValueError(f"Chunk {idx} extends past end of image.")
        chunks.append(
            {
                "idx": idx,
                "hdr_off": off,
                "p_start": p_start,
                "p_end": p_end,
                "flash_addr": flash_addr,
                "size": size,
                "csum": csum,
                "flags": flags,
            }
        )
        off = p_end

    if off != len(img):
        raise ValueError(f"Chunk chain ended at 0x{off:x}, expected 0x{len(img):x}.")
    return chunks


def get_leon2m_unpadded_size(img: bytes, chunks: list[dict]) -> int:
    """Read entry 4 (0x108000, Leon2M unpadded size) from the Chunk 13 partition table."""
    c13 = img[chunks[13]["p_start"] : chunks[13]["p_end"]]
    if len(c13) < 40:
        raise ValueError("Chunk 13 partition table is unexpectedly small.")
    addr, unpadded_sz = struct.unpack(">II", c13[32:40])
    if addr != 0x108000:
        raise ValueError(f"Unexpected Chunk 13 entry 4 flash addr 0x{addr:06x} (expected 0x108000).")
    return unpadded_sz


def locate_and_validate_ddc_site(img: bytes, chunks: list[dict]) -> tuple[int, int]:
    """Verify CHK header and locate the unique `mov 0x50, %l1` DDC init site in Chunk 5."""
    c5 = chunks[5]
    chk_off = c5["p_start"] + 0x6000
    chk_hdr = img[chk_off : chk_off + 8]
    if chk_hdr != EXPECTED_CHK_HEADER:
        raise ValueError(f"Unexpected CHK header at 0x{chk_off:06x}: {chk_hdr.hex()}")

    c5_bytes = img[c5["p_start"] : c5["p_end"]]
    hits = [m.start() for m in re.finditer(re.escape(PREFIX_SIG), c5_bytes) if m.start() % 4 == 0]
    if len(hits) != 1:
        raise ValueError(f"Expected 1 DDC init signature hit in Chunk 5, found {len(hits)}.")

    va = hits[0] + 12  # offset of `a2102050` (`mov 0x50, %l1`)
    tail = c5_bytes[va + 0x24 : va + 0x24 + len(TAIL_SIG)]
    if tail != TAIL_SIG:
        raise ValueError(f"DDC loop tail mismatch at Leon2M VA 0x{va:06x}.")

    patch_byte_offset = c5["p_start"] + va + 3
    if img[patch_byte_offset - 3 : patch_byte_offset + 1] != bytes.fromhex("a2102050"):
        raise AssertionError("Instruction word check failed.")
    return va, patch_byte_offset


def verify_chunk_checksums(img: bytes, chunks: list[dict], unpadded_sz: int) -> bool:
    """Verify Leon2M chunk header checksums; return True if ch5..ch8 store real sums."""
    leon2m = b"".join(img[chunks[i]["p_start"] : chunks[i]["p_end"]] for i in range(5, 9))
    if unpadded_sz > len(leon2m):
        raise ValueError(f"Partition table Leon2M size 0x{unpadded_sz:x} exceeds chunks 5..8 size 0x{len(leon2m):x}.")

    c58_csums = [chunks[i]["csum"] for i in range(5, 9)]
    if all(x == 0xFFFFFFFF for x in c58_csums):
        # Newer container format (1013.0 / 1015.0): every non-0xffffffff chunk matches sum(payload) & 0xFFFF.
        for c in chunks:
            if c["csum"] != 0xFFFFFFFF:
                calc = sum(img[c["p_start"] : c["p_end"]]) & 0xFFFF
                if calc != c["csum"]:
                    raise ValueError(
                        f"Chunk {c['idx']} checksum mismatch: calc=0x{calc:04X}, hdr=0x{c['csum']:04X}."
                    )
        return False

    # Older container format (1005.0 - 1011.0): chunks 5..8 share sum(Leon2M[:unpadded_sz]) & 0xFFFF.
    calc_leon2m = sum(leon2m[:unpadded_sz]) & 0xFFFF
    if not all(x == calc_leon2m for x in c58_csums):
        raise ValueError(
            f"Chunks 5..8 checksum mismatch: calc=0x{calc_leon2m:04X}, hdrs={[hex(x) for x in c58_csums]}."
        )
    return True


def patch_firmware(
    input_path: str,
    output_dir: str,
    write_rollback: bool,
    allow_unknown: bool,
) -> None:
    """Verify a 49" Neo G9 M-A9549GGPA image, apply the DP DDC/CI patch, and verify output."""
    stock = load_input_image(input_path)
    stock_sha256 = hashlib.sha256(stock).hexdigest()
    stock_sum16 = sum(stock) & 0xFFFF

    known = KNOWN_VERSIONS.get(stock_sha256)
    if known is None and not allow_unknown:
        raise ValueError(
            f"Unrecognized firmware SHA-256: {stock_sha256}\n"
            "Only verified 49\" Neo G9 M-A9549GGPA (1005.0 - 1015.0) images are enabled by default.\n"
            "If this is another M-A9549GGPA build for LS49AG95xN, re-run with --allow-unknown."
        )

    versions = sorted({m.group(0).decode("ascii") for m in re.finditer(rb"M-A9549GGPA-[0-9.]+", stock)})
    if not versions:
        raise ValueError("No internal 'M-A9549GGPA-*' version string found; refusing non-Neo G9 image.")

    chunks = parse_nvtsc_chunks(stock)
    unpadded_sz = get_leon2m_unpadded_size(stock, chunks)
    va, patch_byte_offset = locate_and_validate_ddc_site(stock, chunks)
    has_ch58_hdr_sum = verify_chunk_checksums(stock, chunks, unpadded_sz)

    if known is not None:
        assert len(stock) == known["size"], f"Size mismatch for {known['version']}"
        assert stock_sum16 == known["stock_sum16"], f"Sum16 mismatch for {known['version']}"
        assert patch_byte_offset == known["patch_byte_offset"], f"Offset mismatch for {known['version']}"
        assert va == known["va"], f"VA mismatch for {known['version']}"
        ver_label = known["version"]
    else:
        ver_label = versions[0].removeprefix("M-A9549GGPA-")

    # Patch `mov 0x50, %l1` -> `mov 0x52, %l1` (enable bit 1 = DP1 alongside HDMI1 & HDMI2).
    buf = bytearray(stock)
    buf[patch_byte_offset] = 0x52

    expected_diff_offsets = {patch_byte_offset}
    new_ch58_sum = None
    if has_ch58_hdr_sum:
        leon2m_mod = b"".join(bytes(buf[chunks[i]["p_start"] : chunks[i]["p_end"]]) for i in range(5, 9))
        new_ch58_sum = sum(leon2m_mod[:unpadded_sz]) & 0xFFFF
        for i in range(5, 9):
            hdr_off = chunks[i]["hdr_off"]
            struct.pack_into(">I", buf, hdr_off + 8, new_ch58_sum)
            for k in range(8, 12):
                if buf[hdr_off + k] != stock[hdr_off + k]:
                    expected_diff_offsets.add(hdr_off + k)

    modified = bytes(buf)

    # Re-verify container, instruction word, chunk checksums, and exact byte diff.
    mod_chunks = parse_nvtsc_chunks(modified)
    assert modified[patch_byte_offset - 3 : patch_byte_offset + 1] == bytes.fromhex("a2102052")
    assert verify_chunk_checksums(modified, mod_chunks, unpadded_sz) == has_ch58_hdr_sum

    diffs = [(i, a, b) for i, (a, b) in enumerate(zip(stock, modified)) if a != b]
    actual_diff_offsets = {d[0] for d in diffs}
    if actual_diff_offsets != expected_diff_offsets:
        raise AssertionError(f"Unexpected diff offsets: {actual_diff_offsets} != {expected_diff_offsets}")

    mod_sum16 = sum(modified) & 0xFFFF
    mod_sha256 = hashlib.sha256(modified).hexdigest()
    if known is not None and mod_sum16 != known["expected_mod_sum16"]:
        raise AssertionError(
            f"Patched sum16 mismatch for {ver_label}: 0x{mod_sum16:04X} != 0x{known['expected_mod_sum16']:04X}"
        )

    mod_filename = f"M-A9549GGPA-0000.0[{mod_sum16:04X}].img"
    rb_filename = f"M-A9549GGPA-0000.0[{stock_sum16:04X}].img"

    os.makedirs(output_dir, exist_ok=True)
    mod_out = os.path.join(output_dir, mod_filename)
    with open(mod_out, "wb") as f:
        f.write(modified)

    rb_out = None
    if write_rollback:
        rb_dir = os.path.join(output_dir, "stock_rollback")
        os.makedirs(rb_dir, exist_ok=True)
        rb_out = os.path.join(rb_dir, rb_filename)
        with open(rb_out, "wb") as f:
            f.write(stock)

    print()
    print(f"=== Patch Successful (Firmware {ver_label}) ===")
    print(f"Modified image : {mod_out}")
    print(f"  Size         : {len(modified):,} bytes")
    print(f"  Sum16        : 0x{mod_sum16:04X}")
    print(f"  SHA-256      : {mod_sha256}")
    print(f"  Code change  : file 0x{patch_byte_offset:06x} (VA 0x{va:06x}): 0x50 -> 0x52 (mov 0x50, %l1 -> mov 0x52, %l1)")
    if new_ch58_sum is not None:
        print(f"  Chunks 5..8  : updated header checksum to 0x{new_ch58_sum:04X}")
    if rb_out:
        print(f"Stock rollback : {rb_out}")
        print(f"  Sum16        : 0x{stock_sum16:04X}")
        print(f"  SHA-256      : {stock_sha256}")
    print()
    print("Next steps:")
    print("  1. Format a reliable USB flash drive as FAT32.")
    print(f"  2. Copy ONLY '{mod_filename}' to the root directory (keep uppercase '[{mod_sum16:04X}]').")
    print("  3. Plug it into the 49\" Neo G9 Service USB port.")
    print("  4. On the monitor: OSD -> Support -> Software Update.")
    print("  5. Do NOT cut power during flashing.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Patch 49\" Samsung Odyssey Neo G9 firmware M-A9549GGPA (1005.0 - 1015.0) "
            "to enable DDC/CI over DisplayPort."
        )
    )
    parser.add_argument(
        "input_file",
        help="Path to official Samsung M-A9549GGPA*.zip or extracted .img",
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
        help="Skip writing stock_rollback/M-A9549GGPA-0000.0[XXXX].img",
    )
    parser.add_argument(
        "--allow-unknown",
        action="store_true",
        help="Attempt patching unlisted M-A9549GGPA-* versions using structural verification",
    )
    args = parser.parse_args()

    try:
        patch_firmware(
            args.input_file,
            args.output_dir,
            write_rollback=not args.no_rollback,
            allow_unknown=args.allow_unknown,
        )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
