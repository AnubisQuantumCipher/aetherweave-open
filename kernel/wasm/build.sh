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
printf '%s\n'   '31bcff37dc36b37ec6bc6e25a0c1d73a31d6fd4ba7449e0a09d429f037b8690f  authority.ads'   'dfe6b8bce6ef61237881f60a1b3c5b91facefec32480ddc34715f017a6b978e8  authority.adb'   '73477fcfa6ddbde382f8b9fd2c5a2f85e7df03cdab87c94144a2f62cdadff2c7  authority_wasm.ads'   '35a6351ab94a621813cce5e92bdada98ad7c5f4df95b2646dbc0a65051fab91a  authority_wasm.adb'   '5b4e39b0236cdb617dff526e576dbbf703bccfd3845660754e3bb1f3d8747f98  traps.wat' | sha256sum -c -
llvm-gcc --target=wasm32 -O2 -gnat2022 -gnata -gnatwe -c authority.adb
llvm-gcc --target=wasm32 -O2 -gnat2022 -gnata -gnatwe -c authority_wasm.adb
wat2wasm --relocatable traps.wat -o traps.o
wasm-ld --no-entry --gc-sections --export=aw_turn_check --export=aw_transfer_check   --export=aw_advance_field --export=aw_collect_field --export=aw_money_post_field --export=aw_money_move_field --export=aw_money_borrow_field --initial-memory=131072   --max-memory=131072 -z stack-size=32768 -o authority.wasm authority.o authority_wasm.o traps.o
wasm-validate authority.wasm
printf '%s\n' '4c1089d03d6e8657d013d73ac9351982a4cec3f1721ab0d81e1a2c7548ebf1dd  authority.wasm' | sha256sum -c -
python3 "$here/seal_exports.py" authority.wasm authority-scalar.wasm
wasm-validate authority-scalar.wasm
python3 "$here/tag_profile.py" authority-scalar.wasm authority-m1.wasm
wasm-validate authority-m1.wasm
cmp authority-m1.wasm "$root/integrations/sites/native/source/authority-m1.wasm"
sha256sum authority.wasm authority-scalar.wasm authority-m1.wasm
