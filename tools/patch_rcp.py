"""Fix the E72 hang in Koenkk's 2025.3.1 Thread firmware (CC2652P "other").

    python patch_rcp.py OUTPUT.hex              downloads Koenkk's release and patches it
    python patch_rcp.py INPUT.hex OUTPUT.hex    patches a file that you already have

When the border router removes a sleepy child's address from the radio's source
match table, otPlatRadioClearSrcMatchExtEntry() in the original firmware:

1. reads the 8-byte address with LDRD from an address that isn't a multiple of 4.
   The CPU faults, and the fault handler is an endless loop: the radio is silent
   until it's reset.
2. looks the address up without reversing its bytes, although it's stored reversed.
3. has a misplaced parenthesis, so it uses entry 1 instead of the entry it found.

The patch rewrites 44 bytes of that function in place. Nothing else changes.
dady8889 found the parenthesis bug:
https://github.com/Koenkk/OpenThread-TexasInstruments-firmware/issues/7
The same fix as source code is in radio/.
"""

import hashlib
import io
import sys
import urllib.request
import zipfile

from intelhex import IntelHex

NAME = "CC1352P2_CC2652P_other_ot_rcp_2025_3_1"
URL = f"https://github.com/Koenkk/OpenThread-TexasInstruments-firmware/releases/download/2025.3.1/{NAME}.zip"
SHA256 = "3df473eac2b94aa9c5d00387c3f28d11eba5a216bb0c76b4957214163fdb1fe8"  # of the .hex

START = 0x36E4
OLD = bytes.fromhex(
    "d1e90067"  # ldrd r6, r7, [r1]     faults when r1 isn't aligned
    "1649"      # ldr  r1, =table
    "00230c46dab2013301ebc300d0e900894f4508bf464502d00a2bf3d1ff22ff2a"  # find the entry
    "14bf01250025"  # r5 = (index != NONE)
)
NEW = bytes.fromhex(
    "0f684e68"  # ldr  r7, [r1]; ldr r6, [r1, #4]   these may be unaligned
    "36ba3fba"  # rev  r6, r6; rev r7, r7           same byte order as the table
    "1549"      # ldr  r1, =table
    "00230c46dab2013301ebc300d0e900894f4508bf464502d00a2bf3d1ff22ff2a"
    "1546"      # mov  r5, r2           r5 = index
)
assert len(OLD) == len(NEW) == 44


def download():
    """Koenkk's original .hex, as text."""
    with urllib.request.urlopen(URL, timeout=60) as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    data = archive.read(f"{NAME}.hex")
    if hashlib.sha256(data).hexdigest() != SHA256:
        sys.exit("The download isn't the firmware the patch was made for.")
    return data.decode("ascii")


def patch(image):
    """Fix an IntelHex image in place."""
    if bytes(image.tobinarray(start=START, size=len(OLD))) != OLD:
        sys.exit("This isn't the firmware the patch was made for, or it's already patched.")
    image.puts(START, NEW)


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    image = IntelHex(sys.argv[1] if len(sys.argv) == 3 else io.StringIO(download()))
    patch(image)
    image.write_hex_file(sys.argv[-1])
    print(f"Wrote {sys.argv[-1]}")


if __name__ == "__main__":
    main()
