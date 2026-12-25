#!/usr/bin/env bash
# Compiles and runs the C++ tests.
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
cxx="${CXX:-c++} -std=c++20 -Wall -Wextra"

$cxx -Werror tests/test_watchdog.cpp -o "$out/watchdog"
"$out/watchdog"
$cxx -Itests/stubs tests/test_stream_server.cpp components/stream_server/stream_server.cpp -o "$out/stream_server"
"$out/stream_server"
