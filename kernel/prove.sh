#!/bin/sh
# Standalone, offline. A proof failure MUST propagate to CI.
set -eu
cd "$(dirname "$0")"
gprbuild -p -P authority_kernel.gpr
gnatprove -P authority_kernel.gpr -u authority.adb --mode=flow --checks-as-errors=on --warnings=error --report=all
gnatprove -P authority_kernel.gpr -u authority.adb --mode=all --level=2 --checks-as-errors=on --warnings=error --proof-warnings=on --report=all
