#!/bin/sh
# Requires the separately verified pinned AdaWebPack/LLVM16/WABT toolchain.
# Builds only in a fresh caller-selected output directory, never overwrites source.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
root=$(CDPATH= cd -- "$here/../.." && pwd)
test "$#" = 1 || { echo "usage: $0 FRESH-OUTPUT-DIRECTORY" >&2; exit 2; }
test ! -e "$1" || { echo "output must be fresh" >&2; exit 1; }
mkdir -p "$1"
out=$(CDPATH= cd -- "$1" && pwd)
case "$out/" in "$root/"*) echo "output must be outside source" >&2; exit 1;; esac
llvm-gcc --version | grep -F "llvm-gcc 14" >/dev/null
wasm-ld --version | grep -F "16.0.6" >/dev/null
test "$(wat2wasm --version)" = "1.0.32"
cp "$root/kernel/src/authority.ads" "$root/kernel/src/authority.adb"    "$here/authority_wasm.ads" "$here/authority_wasm.adb" "$here/traps.wat" "$out/"
cd "$out"
printf '%s\n'   '17530010f0ff0effb70668ff1b85d06fbd967bca2d59b42aa476115593ffd59b  authority.ads'   '3f570735e3217ee377e3a8aa5976e32e959f1179fdab101c35708c682b897598  authority.adb'   '4751a42001230e1151341802f7898b9030a8951ec19fc1a46f1761e226257ead  authority_wasm.ads'   '8cae8ebeab62ae46f1266ff705b5696238e9ea40f0fd3b00f02f7de6807bec47  authority_wasm.adb'   '5b4e39b0236cdb617dff526e576dbbf703bccfd3845660754e3bb1f3d8747f98  traps.wat' | sha256sum -c -
llvm-gcc --target=wasm32 -O2 -gnat2022 -gnata -gnatwe -c authority.adb
llvm-gcc --target=wasm32 -O2 -gnat2022 -gnata -gnatwe -c authority_wasm.adb
wat2wasm --relocatable traps.wat -o traps.o
wasm-ld --no-entry --gc-sections --export=aw_turn_check --export=aw_transfer_check   --export=aw_advance_field --export=aw_collect_field --initial-memory=131072   --max-memory=131072 -z stack-size=32768 -o authority.wasm authority.o authority_wasm.o traps.o
wasm-validate authority.wasm
printf '%s\n' '239cc2840479e97be2f0e95134bdade76ff1d666e731e566313f9306d966e8a6  authority.wasm' | sha256sum -c -
python3 "$here/seal_exports.py" authority.wasm authority-scalar.wasm
wasm-validate authority-scalar.wasm
python3 "$here/tag_profile.py" authority-scalar.wasm authority-m0.wasm
wasm-validate authority-m0.wasm
cmp authority-m0.wasm "$root/integrations/sites/native/source/authority-m0.wasm"
sha256sum authority.wasm authority-scalar.wasm authority-m0.wasm
