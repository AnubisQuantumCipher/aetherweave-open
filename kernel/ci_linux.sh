#!/bin/bash
# Run only on a clean x86_64 Linux CI runner, from the kernel directory.
set -euo pipefail
cd "$(dirname "$0")"
test "$(uname -sm)" = "Linux x86_64"
dest=$(mktemp -d)
while read -r name digest; do
    package=${name%%-x86_64-linux-*}
    version=${name#*-x86_64-linux-}
    tag="$package-${version%.tar.gz}"
    curl -fsSL --proto '=https' --proto-redir '=https' \
      "https://github.com/alire-project/GNAT-FSF-builds/releases/download/$tag/$name" -o "$dest/$name"
    printf '%s  %s\n' "$digest" "$dest/$name" | sha256sum -c -
    tar xzf "$dest/$name" -C "$dest"
    test -d "$dest/${name%.tar.gz}/bin"
    export PATH="$dest/${name%.tar.gz}/bin:$PATH"
done < evidence/toolchain-pins.txt
gnatls --version
gprbuild --version
gnatprove --version
exec sh verify_linux.sh
