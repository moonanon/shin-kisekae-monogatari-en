#!/usr/bin/env bash
# Run a Lua script against the ROM in Mesen 2's headless test runner (no window, no audio).
#
#   tools/emu/mesen.sh <script.lua> [rom]     # rom defaults to the original in roms/ (or $PM_ROM)
#
# The script drives everything: emu.addEventCallback / addMemoryCallback, emu.read(addr, memType),
# emu.setInput, emu.takeScreenshot, print() to stdout, emu.stop(exitCode) to finish.
# Mesen: $MESEN, default ~/Applications/Mesen2/Mesen. Its bundled C++ runtime clashes with the
# system's (std::bad_cast at start-up), so the system libstdc++ is preloaded.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
mesen="${MESEN:-$HOME/Applications/Mesen2/Mesen}"
rom="${2:-${PM_ROM:-"$repo/roms/Shin Kisekae Monogatari (Japan).gba"}}"
script="$(realpath "$1")"
# The runner does not start in the repo: scripts resolve relative paths against PM_REPO.
export PM_REPO="$repo"
# The test runner stops a script after 100 s of wall time unless --timeout (seconds) says otherwise: PM_TIMEOUT.
LD_PRELOAD=/usr/lib64/libstdc++.so.6 exec "$mesen" --testrunner --timeout="${PM_TIMEOUT:-100}" "$script" "$rom"
