#!/usr/bin/env bash
# Builds the Thread radio firmware for the E72 (CC2652P) from source.
#
# Needs Linux x86_64. On any computer with Docker, from the repository's root:
#
#   docker run --rm --platform linux/amd64 -v "$PWD:/repo" -w /repo ubuntu:24.04 bash radio/build.sh
#
# The result is in dist/. Set PATCH=0 to build Koenkk's 2025.3.1 without our fix.
#
# This downloads TI's SysConfig, which generates the pin and radio settings, and installs it
# unattended. By running this script you accept TI's licence for it.
set -euo pipefail

PATCH=${PATCH:-1}
VERSION=2025.3.1
OT_TI_COMMIT=3537acacb3f05b82dbf834ee6413cad27f5a8662  # what Koenkk's 2025.3.1 release was built from

SYSCONFIG_URL=https://dr-download.ti.com/software-development/ide-configuration-compiler-or-debugger/MD-nsUM6f7Vvb/1.18.1.3343/sysconfig-1.18.1_3343-setup.run
SYSCONFIG_SHA256=3daf4a3390c4b1ec0924a5a8f6de57d409959616bd13d9303631e7c7c13ba338
GCC_URL=https://developer.arm.com/-/media/Files/downloads/gnu-rm/9-2020q2/gcc-arm-none-eabi-9-2020-q2-update-x86_64-linux.tar.bz2
GCC_SHA256=5adc2ee03904571c2de79d5cfc0f7fe2a5c5f54f44da5b645c17ee57b217f11f

repo=$(cd "$(dirname "$0")/.." && pwd)
sudo=$([ "$(id -u)" = 0 ] || echo sudo)

$sudo apt-get update -q
$sudo env DEBIAN_FRONTEND=noninteractive apt-get install -yq --no-install-recommends \
    bzip2 ca-certificates cmake g++ git make ninja-build python3 wget

fetch() {  # URL SHA256 FILE
    wget -q --tries 4 -O "$3" "$1"
    echo "$2  $3" | sha256sum -c -
}
if [ ! -d /opt/gcc-arm-none-eabi-9-2020-q2-update ]; then
    fetch "$GCC_URL" "$GCC_SHA256" /tmp/gcc.tar.bz2
    $sudo tar xjf /tmp/gcc.tar.bz2 -C /opt
fi
if [ ! -d /opt/ti/sysconfig_1.18.1 ]; then
    fetch "$SYSCONFIG_URL" "$SYSCONFIG_SHA256" /tmp/sysconfig.run
    chmod +x /tmp/sysconfig.run
    $sudo /tmp/sysconfig.run --mode unattended --prefix /opt/ti/sysconfig_1.18.1
fi
export PATH=/opt/gcc-arm-none-eabi-9-2020-q2-update/bin:$PATH
export TI_SYSCONFIG_ROOT=/opt/ti/sysconfig_1.18.1

# The build only works in this folder: its scripts have the path written into them.
$sudo mkdir -p /data
$sudo chown "$(id -u)" /data
rm -rf /data/ot-ti
git init -q /data/ot-ti
cd /data/ot-ti
git fetch -q --depth 1 https://github.com/Koenkk/ot-ti.git "$OT_TI_COMMIT"
git checkout -q FETCH_HEAD
git submodule update -q --init --recursive --depth 1

name=CC1352P2_CC2652P_other_ot_rcp_${VERSION//./_}
if [ "$PATCH" = 1 ]; then
    git apply "$repo/radio/ot-ti.patch"
    git -C openthread apply "$repo/radio/openthread.patch"
    name+=_fixed
fi

CC1352P_2_OTHER=true FW_VERSION=$VERSION ./script/build CC1352P_2_LAUNCHXL
mkdir -p "$repo/dist"
arm-none-eabi-objcopy -O ihex build/bin/ot-rcp.out "$repo/dist/$name.hex"
cp build/bin/ot-rcp.out "/tmp/$name.elf"

# The licences of everything that's compiled in must go with the firmware.
sdk=third_party/ti_simplelink_sdk/repo_cc13xx_cc26xx
for file in LICENSE openthread/LICENSE "$sdk"/license_simplelink_*.txt \
    third_party/freertos/repo/LICENSE.md third_party/mbedtls/repo/LICENSE; do
    printf '\n======== %s ========\n\n' "$file"
    cat "$file"
done > "$repo/dist/radio-licences.txt"

cd "$repo/dist"
sha256sum "$name.hex"
