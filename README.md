# Baofeng Memory Corruption — test environment & firmware testing

This repository documents a receive-path (over-the-air) memory-safety finding in the Baofeng
DM-32 / DM-32UV stock firmware family (DP570UV lineage; C-SKY CK803 + HR-C7000).

**This README is the operational guide**: how to set up the test environment and how to check a
firmware image — including third-party builds — for the finding.

- Full technical writeup, proofs and address tables: **[WRITEUP.md](WRITEUP.md)**
- Independent reproduction / verification report: **[WHITEPAPER-verification.md](WHITEPAPER-verification.md)**
- Deeper research notes and history: **[REFERENCE.md](REFERENCE.md)**

---

## Table of contents

- [What you can test](#what-you-can-test)
- [Requirements](#requirements)
- [Set up the test environment](#set-up-the-test-environment)
- [Check a firmware image](#check-a-firmware-image)
- [Interpreting the result](#interpreting-the-result)
- [Deeper static analysis](#deeper-static-analysis)
- [Confirm a running result (optional)](#confirm-a-running-result-optional)
- [Scope and limits](#scope-and-limits)
- [Offline self-check](#offline-self-check)

---

## What you can test

Two complementary checks, from quick to thorough:

| Check | Tool | Answers | Needs |
|---|---|---|---|
| Quick triage | `tools/check_firmware.py` | Is the known defect present in this image? | C-SKY binutils |
| Full static scan | `tools/scan_stock_firmware.py` | Exact per-version addresses and symbol map | C-SKY binutils |
| Dynamic run | `demo.py qemu …` | Does it reproduce on the modelled hardware? | C-SKY QEMU |

The quick triage is the right starting point for an unknown or third-party image.

## Requirements

- Python 3.11+ (3.14 used in the verification report), in a project venv — **not** conda base
- `pip install -r requirements.txt`
- C-SKY binutils for the static checks (built once; see below)
- A custom C-SKY QEMU for the optional dynamic runs

All commands run from the repository root and work from an arbitrary checkout path. Generated
output lands under `runs/`. The commands below assume the project venv is active, so `python3`
means the venv interpreter.

## Set up the test environment

Pick **one** Python environment — Option A (conda) pins the Python version and installs every
dependency in one step; Option B (venv) is the plain-Python path — then do the shared steps.

### Option A — conda (recommended)

A dedicated conda env locks the Python version so nothing drifts. Do **not** use conda `base` (it
is often an old Python and missing packages); create the project env from the pinned
[`environment.yml`](environment.yml):

```sh
conda env create -f environment.yml      # creates env "baofeng": Python 3.14 + requirements.txt
conda activate baofeng
python3 --version                        # expect 3.14.x
```

Update it after `requirements.txt` changes:

```sh
conda env update -f environment.yml --prune
```

### Option B — venv (plain Python)

```sh
conda deactivate                         # if conda base is active, leave it first
python3 -m venv .venv && . .venv/bin/activate
python3 --version                        # expect 3.11+ (3.14 in the report)
pip install -r requirements.txt
```

### Shared steps (either environment)

```sh
# C-SKY disassembler (required by the firmware checks)
python3 demo.py setup binutils           # builds dependencies/binutils-build
#   already have one? export CSKY_BINUTILS=/path/to/binutils-build  instead

# (optional) custom C-SKY QEMU, only needed for dynamic runs
pip install ninja
python3 demo.py setup qemu               # == tools/bootstrap_qemu.sh
```

If the QEMU build fails resolving `gdbus-codegen`, configure it with a clean `PATH` so it uses
the system interpreter (noted in [WHITEPAPER-verification.md](WHITEPAPER-verification.md#2-how-i-emulated-it)).

### Confirm the right interpreter

Whichever option you chose, `python3` must be the project environment — not Anaconda `base`. With
Anaconda installed, `python3` can silently resolve to `~/anaconda3/bin/python3` (Python 3.9,
missing `matplotlib`/`qrcode`/`zxing-cpp`), which is below the 3.11 floor and breaks waveform/QR
builds, plots, `demo.py verify` and the emulation. Check it:

```sh
python3 -c "import sys; print(sys.executable, sys.version.split()[0])"
# WRONG:         /home/you/anaconda3/bin/python3 3.9.12
# RIGHT (conda): /home/you/anaconda3/envs/baofeng/bin/python3 3.14.x
# RIGHT (venv):  /path/to/BaoFengMemoryCorruption/.venv/bin/python3 3.14.4
```

If it is wrong: `conda activate baofeng`, or `conda deactivate && source .venv/bin/activate`, or
stop base auto-activating with `conda config --set auto_activate_base false`. You can always call
the interpreter explicitly (`.venv/bin/python3 …` or `conda run -n baofeng python3 …`). The static
`check_firmware.py` works even under conda base (stdlib plus the binutils subprocess only), but
everything else expects the project environment.

## Check a firmware image

Keep a downloaded or third-party image in its own directory and pass it by path:

```sh
mkdir -p runs/thirdparty-fw
cp /path/to/someones-firmware.bin runs/thirdparty-fw/

python3 tools/check_firmware.py runs/thirdparty-fw/someones-firmware.bin \
  --cache runs/fw-scan-cache
```

Check several at once, and save a machine-readable report:

```sh
python3 tools/check_firmware.py firmware/stock-images/*.bin \
  --cache runs/fw-scan-cache --json --out runs/firmware-check.json
```

The checker accepts both raw flash dumps and `BFUV32-V2` vendor-update files, prints the image
SHA-256 and detected version string, and exits `1` if any image is **VULNERABLE**, `2` if an
image is **UNRECOGNIZED** and none were vulnerable, else `0`.

Example (abridged):

```text
=== DM32.01.01.049-03107b6f600e.bin ===
  sha256:  03107b6f600e7fa95105af8324cff349c0f17fe30db249c14d11e79baa8da97a
  version: DM32.01.01.049
  format:  vendor-update
  VERDICT: VULNERABLE
  DMR reassembly unchecked copy   : PRESENT
  APRS record-store overflow      : PRESENT
  APRS latitude saved-PC field    : PRESENT
  targets: copy 0x30254b8  idle-hook 0x426c4  counter 0x3c5e0
```

## Interpreting the result

| Verdict | Meaning | What to do |
|---|---|---|
| **VULNERABLE** | Loaded as a stock-layout CK803 DM-32 image and at least one known signature matched; exact targets resolved. | The vulnerable code is present and targets are resolvable. A running proof additionally needs a modelled emulator/radio. |
| **NOT-MATCHED** | Loaded as a stock-layout image, but no known signature matched. | **Not a clean bill of health.** The stock defect is absent *as written*, but a modified parser must be reviewed by hand. |
| **UNRECOGNIZED** | Not a stock-layout CK803 DM-32 image (a clean-room rebuild, other hardware, or a non-firmware file). | The automated check cannot speak to it. Analyze that firmware's own receive path directly. |

Two cautions worth repeating:

- **`NOT-MATCHED` and `UNRECOGNIZED` are not "safe."** They mean the specific stock signatures did
  not match; they say nothing about defects unique to a modified or rewritten build.
- **Same baseband chip is not evidence of the bug.** The checker only recognizes the CK803 /
  HR-C7000 lineage. Other families (e.g. MK22 / HR-C6000 radios) are a different instruction set and
  memory map and are out of scope for this tool.

## Deeper static analysis

For the full symbol map, per-version addresses, and the validated instruction-sequence evidence
behind each verdict, run the underlying scanner directly:

```sh
python3 tools/scan_stock_firmware.py runs/thirdparty-fw/someones-firmware.bin \
  --cache runs/fw-scan-cache --out runs/thirdparty-scan
```

To pin provenance so a rerun aborts on any mismatch, record the image hash in
[firmware/catalog.json](firmware/catalog.json); the profile/signature pipeline is
`tools/make_firmware_signatures.py`, `tools/render_firmware_addresses.py`, and
`tools/verify_firmware_profiles.py`.

## Confirm a running result (optional)

A static **VULNERABLE** verdict establishes the code and resolvable targets; it is not a running
demonstration. To go further on a supported build:

1. Take the addresses resolved by the scan.
2. Rebuild the proof for those addresses with `tools/build_led_for_firmware.py`.
3. Run it under the custom C-SKY QEMU. The bundled `dm32` machine faithfully models the `.032`
   and `.049` hardware; newer/revised variants (e.g. `.050`, the `L01` branch) need the machine
   extended first. See [WRITEUP.md](WRITEUP.md) and
   [WHITEPAPER-verification.md](WHITEPAPER-verification.md#5-manufacturersourced-firmware-and-newer-versions).

The bundled emulated proofs run via:

```sh
python3 demo.py qemu led    --out runs/led-emulation
python3 demo.py qemu qr-049  --out runs/qr-049-emu
# led-049, screen, tx, hotmic, flash, flash-probe likewise
```

## Scope and limits

This is memory corruption in identified firmware — not a vendor backdoor and not universal. An
attacker needs RF equipment in range transmitting to a radio that is on and configured to receive.
Static coverage is broad across the hash-pinned catalog; demonstrated running exploitation is
asserted only where shown (see the firmware matrix in [WRITEUP.md](WRITEUP.md)). Describe emulator
results and physical RF results accurately, and update the firmware matrix only from identified
binary or physical evidence.

## Offline self-check

Verify the shipped payload sources and waveform hashes without any radio:

```sh
python3 demo.py verify
```
