# M1 static Ada/SPARK WebAssembly build

This is a narrow authority module, not an Ada rewrite of the game. Native GNATprove verifies the original SPARK package, not the compiler translation, JS/Python wrapper, WAT trap handlers, sealing utility, hosting/database runtime or entire simulation. The exact Ada spec/body must not change without a new proof.

## Reproducible offline kernel build

The mandatory hosted module is checked in at `integrations/sites/native/source/authority-m1.wasm`. Its SHA-256 is `094e136fa41328fcafe06d1c1f64a140ca6a5928afba12bc2d8faee53814ce85`. It is generated from the original Authority source plus `authority_wasm.ads/.adb` and two immediate-trap WAT handlers. There are no linked GNAT runtime library objects, no imports, exactly seven scalar i64 function exports, and a fixed 128 KiB inaccessible internal memory. Assertions are enabled. Failure traps do not resume. Only a build-time static Wasm import is used. The final artifact contains a versioned profile metadata custom section.

The qualified free toolchain was AdaWebPack GNAT-LLVM 14 (24.0.0), Debian LLD/LLVM 16.0.6 and WABT 1.0.32, on Linux x86-64. See [maintainer release](https://github.com/godunko/adawebpack/releases/tag/24.0.0) and [GNAT-LLVM source](https://github.com/AdaCore/gnat-llvm). Use a disposable Linux development environment, not your production account. Download the exact URLs in `toolchain-pins.txt`, verify every SHA-256 before extraction, and verify the package's signed header/payload with `verify_rpm.py` in a fresh temporary directory containing `gh.rpm` and `copr.key`. That script uses Sequoia `sqv` and `zstd`, performs signature and payload checks, and extracts regular files only (no RPM scriptlets). The COPR publisher key fingerprint is 2D0A1E86AC364E1CA18B4791DC46EC86EE4B80FC. The older GitHub binary asset has no server-published digest; the project key/signatures and exact pinned digests are therefore material. The Debian dependency hashes were independently checked against signed Debian indices; retain these exact pins or requalify a changed toolchain.

For local isolated extraction of the pinned Debian components, after digest verification use `dpkg-deb -x PACKAGE.deb deps`; do not install system packages or run maintainer scripts. Set PATH to the extracted RPM `usr/bin`, Debian `usr/bin` and `usr/lib/llvm-16/bin`, LD_LIBRARY_PATH to the extracted Debian x86-64 and LLVM-16 libraries, and ADA_INCLUDE_PATH/ADA_OBJECTS_PATH to RPM's `usr/lib/rts-native/adainclude` and `adalib`. This uses free public binaries only; no paid service required. In a Linux environment with those exact tools available:

```sh
kernel/wasm/build.sh /absolute/fresh/output
```

The script checks the Ada/wrapper/trap sources, builds static relocatable objects, links only those objects, validates Wasm, seals export metadata (all non-export bytes unchanged), tags the precise version, and compares the generated module byte-for-byte with the checked-in asset. Raw linked SHA `4c1089d03d6e8657d013d73ac9351982a4cec3f1721ab0d81e1a2c7548ebf1dd`; untagged scalar SHA `663fce543083ede432d25c4c4c4206975a63a9f15396c19b2d01917ff9a66526`. The tagged module is used by the actual native Worker.

The build-time Sites admission checks pin the exact proved Authority Ada files, Python policy, standalone hosted profile template, local portable baseline, JS glue and Wasm module. At boot the Worker checks the profile custom section, complete export list and no imports, runs allow/deny probes, and binds the exact callback before engine import. Every successor uses canonical decimal strings with i64/BigInt inside Wasm, no lossy JS Number conversion, and the Python caller compares the exact returned tuple to the expected contract. A trap, absent bridge, incorrect version, wrong tuple or malformed result fails closed. Static compiled WebAssembly.Module does not expose original module bytes for runtime rehash; the build/deployment artifact hash and static admission are the trust link, not runtime cryptographic attestation. Profile labels alone cannot authenticate a binary.

## Test and source license boundaries

`fixtures/` contains tiny deliberately wrong test modules, including an untagged module, trap module and wrong-successor module. These are only for disposable testing; the Sites builder copies only the pinned qualified `authority-m1.wasm` asset. The original WAT and profile tag are available for the synthetic modules. Test package:
```sh
cd integrations/sites/native
npm ci --ignore-scripts
python3 build.py
for suite in test test-ambient test-guided-restart test-onboarding test-pilot-limits test-recovery; do node "$suite.mjs"; done
python3 test-wasm-profile.py
python3 tests/ui-correction/run.py
```

The original Ada package proof covers scalar transition operations, not the whole game. The wrapper is in SPARK mode but has separate unproved proof obligations; its executable behavior and fault paths are tested. M1 adds exact bounded postings and pair moves to the Ada source; the game uses integer-cent balances, independently replays operation journals, and applies historical conversion only on explicit staged mutation. Python still owns rule budgets and identity eligibility. Full proof must pass for this changed package before release.

The AdaWebPack repository advertises [BSD-3-Clause and GPL-3.0](https://github.com/godunko/adawebpack); GNAT-LLVM compiler is GPLv3+. The RPM metadata reports MIT, which is not a blanket license conclusion. No compiler binaries are distributed here. AetherWeave authored sources, wrapper and trap code use the repository's MIT license. The application module links only these compiled authored objects and no third-party runtime library. Review generated-code/runtime exceptions and all component obligations before redistributing a changed toolchain or built runtime. These notices do not certify third-party licensing compliance for arbitrary builds.

For native-to-Wasm parity, first build the original host checker using the separately pinned native GNAT toolchain, then record and compare the M0 and new M1 test matrices:
```sh
gprbuild -p -P kernel/authority_kernel.gpr
python3 kernel/wasm/tests/record_native.py "$PWD/kernel" /tmp/m1-native-vectors.jsonl
node kernel/wasm/tests/compare.mjs integrations/sites/native/source/authority-m1.wasm /tmp/m1-native-vectors.jsonl
```
Use a fresh temporary path or caller-owned test file. This exercises native output and exact BigInt module output, not an independently proved compiler.

## Release and private recovery

Portable `python-v1` remains the default source/wheel; Linux source staging and Sites packaging are distinct. Do not use a portable writer against a native-required game after a profile/epoch switch. Keep old writers stopped, preserve exact committed state and outstanding jobs, reconcile receipts and establish a verified profile transition before rollout. Existing owner-only signed Sites are a separate deployment model: a mandatory hosted profile may use a qualified mandatory native M0 runner for its recovery counterpart, or refuse its fallback write. It must bind authenticated signed jobs/results to the correct deployment profile/ABI/epoch without weakening exact checkpoint/revision/owner and recovery checks. Shared Worker qualification does not certify that separate signed-wrapper deployment. Never overwrite the private Site with this public worker.
