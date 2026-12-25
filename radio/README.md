# E72 firmware from source

`build.sh` builds the Thread firmware for the E72-2G4M20S1E from the source of
[Koenkk's 2025.3.1 release](https://github.com/Koenkk/OpenThread-TexasInstruments-firmware), with our
fix for [the crash](../README.md#the-crash-fix).

| Patch | Fixes |
|---|---|
| `ot-ti.patch` | The unaligned read, and the misplaced parenthesis |
| `openthread.patch` | The byte order of the address. OpenThread has since fixed this in the same way. |

Everything is fetched at a fixed version. On any computer with Docker, from the repository's root:

    docker run --rm --platform linux/amd64 -v "$PWD:/repo" -w /repo ubuntu:24.04 bash radio/build.sh

The result is `dist/CC1352P2_CC2652P_other_ot_rcp_2025_3_1_fixed.hex`. Flash it as in
[step 4](../README.md#4-back-up-the-e72-and-flash-thread), in place of `thread.hex`.

**The fixed result hasn't run on a real board yet**, only its fixed function on a simulated processor. `tools/patch_rcp.py` makes the version that has.

With `PATCH=0`, the script builds the original firmware. On 25 December 2026 the result was identical to
Koenkk's release, except for the build date and time.

The build downloads and installs TI's SysConfig, which has its own licence. The firmware may only be used on
TI devices, see `dist/radio-licences.txt`.
