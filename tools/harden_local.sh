#!/bin/bash
# Local Tiny Tapeout hardening, no GitHub Actions and no Docker (free tools only).
# Same LibreLane version the TT action uses for ihp-sg13cmos5l (tt-gds-action@ttihp27a: 3.1.0.dev4), from nix.
#
# One-time setup (2026-11-20, on the box):
#   single-user nix (sh <(curl -L https://nixos.org/nix/install) --no-daemon) with
#     extra-substituters = https://nix-cache.fossi-foundation.org (+ its public key) in ~/.config/nix/nix.conf
#   nix build github:librelane/librelane/3.1.0.dev4#librelane -o $HARD/ll-result
#   git clone https://github.com/TinyTapeout/tt-support-tools $HARD/tt ; python venv with its requirements
#   PDK (the fossi web mirror returned HTTP 500, so via the GitHub releases source):
#     ciel enable --pdk-root $HARD/pdk --pdk-family ihp-sg13 \
#       --data-source github-releases:fossi-foundation/ciel-releases 89d42ee6d2fd9b50b86a1aada6fee6673c3e6008
# Per run: a worktree of this repo at $1 with tt -> $HARD/tt, then
#   tt/tt_tool.py --create-user-config --pdk ihp-sg13cmos5l ; mkdir -p runs/wokwi ; this script
# Run it with a clean environment (oss-cad-suite's VERILATOR_ROOT breaks the lint step):
#   env -i HOME=$HOME USER=$USER PATH=/usr/bin:/bin nohup tools/harden_local.sh <worktree> > harden.log 2>&1 &
HARD=${HARD:-/workspace/hardening}
. $HOME/.nix-profile/etc/profile.d/nix.sh
cd "$1"
export PDK_ROOT=$HARD/pdk
date
$HARD/ll-result/bin/librelane --pdk-root $PDK_ROOT --pdk ihp-sg13cmos5l --run-tag wokwi --force-run-dir runs/wokwi src/config_merged.json
echo "EXIT $?"; date
