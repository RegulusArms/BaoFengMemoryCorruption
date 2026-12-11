# Independent Verification Whitepaper — Baofeng DM‑32UV Receive‑Path Memory Corruption

**Status:** independent reproduction against the genuine stock firmware binaries in a faithful
emulator. No new over‑the‑air test was performed for this report; physical RF confirmation is
cited from the repository's recorded hardware results.

**Scope of this document.** This is a verification report produced while reviewing the
`BaoFengMemoryCorruption` / *Tactical Wisdumb* project. It summarises (1) what the vulnerability is,
(2) how I rebuilt the toolchain and emulated it end‑to‑end, (3) a data‑integrity defect I found and
corrected (a stale waveform fingerprint for one payload), (4) the evidence that the finding is
real and reproducible on the actual firmware images rather than an artefact of the test rig, and
(5) an independent scan of firmware sourced from the manufacturer's own downloads, including the
newest available versions.

---

## 1. The vulnerability

The target is the **DP570UV stock firmware family** shipped as the Baofeng DM‑32 / DM‑32UV and several
regional rebadges, running on a C‑SKY CK803S core with an HR‑C7000 baseband. The receiver turns
**attacker‑supplied radio data into code execution** through two independent entry routes.

### 1.1 DMR reassembly route (primary)

An addressed DMR data message is reassembled from fragments into a fixed buffer. The reassembly copy
is **unchecked**: fragment data is copied past the end of the destination buffer, and the copy offset
itself lives in memory the copy can reach. By overrunning the buffer the attacker overwrites that copy
offset, turning the *next* fragment into a **chosen‑address memory write**. With that primitive the
attacker:

1. stages shellcode into executable RAM using ordinary in‑range reassembly bytes, then
2. redirects a **live firmware callback** (the scheduler idle hook) to the staged code.

From there the resident runs with the stock ABI and calls services the firmware already exports —
drawing to the LCD, keying PTT, programming flash, or emitting a new DMR packet. There is no need to
synthesise a general‑purpose shell; the radio's own routines are the payload surface.

Decoded‑RX handler addresses (from the project's analysis):

| Firmware | Reassembly handler |
|---|---|
| DM32.01.01.032 | `0x03024fd8` |
| DM32.01.01.049 | `0x0302542c` |

### 1.2 APRS route (independent)

A compact APRS position message carries a **saved‑return overwrite hidden in the latitude field**.
Parsing the position report corrupts a saved return address on the stack, redirecting control when the
handler returns. This route is separate from the reassembly defect and is reachable from a single
received position message.

### 1.3 Affected population

The project's hash‑pinned catalog contains 16 distinct stock images across the original‑hardware,
HR‑vocoder, revised‑hardware and official‑download branches; all contain the unchecked reassembly
sequence and both APRS copy layouts. That establishes the *code* defect broadly. **Executable** proof
(with absolute addresses/ABI) is asserted only where demonstrated: `.032` for both routes and `.049`
for reassembly.

### 1.4 What the vulnerability allows an attacker to do

The core outcome is **receive‑path remote code execution**: a crafted transmission, received by a
radio that is merely powered on and listening on the targeted frequency/DMR configuration, runs
attacker‑controlled code on the radio's microcontroller — no physical access, no cable, no debugger,
and no action by the owner. Once executing, the attacker calls the firmware's **own built‑in
routines** with the normal ABI, so the practical question is not "can code run" but "what can the
radio already do." Each capability below is backed by a proof in the repository.

| Capability | What the attacker gains | Persistence |
|---|---|---|
| Arbitrary code execution | Full control of the radio's microcontroller | RAM‑resident until reset |
| Control the **display** (`PWNED`, full‑screen QR, greyscale image) | Spoof the screen — fake messages/status, phishing QR | Until reset |
| Key the **transmitter** (PTT) | Force the radio to transmit on command | Bounded burst |
| **HotMic** | Covertly key TX and stream the **live microphone** — turn the handheld into a bug | Until reset or power‑off |
| **Flash rewrite** (persistent label) | Modify stored firmware resources | **Survives power‑off** |
| **Radio‑to‑radio** | A compromised radio *originates the next exploit packet* at another radio | Propagation potential |
| **GPS/location return** (`.049`) | Exfiltrate the radio's position over the air | Until reset |
| CPS serial reply (`RCEFLAG`) | Code execution visible to the programming software | — |

The highest‑impact outcomes are **eavesdropping** (hot‑mic makes a silent receiver transmit its
surroundings), **location disclosure**, **forced transmission / denial** (keying TX can interfere or
tie up the radio), **persistent tampering** via the flash write, and **self‑propagation**, where one
compromised radio attacks another without the attacker needing range to every target. This is control
of an embedded radio rather than a Unix shell, but for a communications device the combination
compromises confidentiality, integrity and availability.

**Boundaries.** It is memory corruption in identified firmware, **not** a vendor backdoor and **not**
universal. The attacker needs RF equipment in range transmitting to a radio that is on and configured
to receive the message. Most effects are RAM‑resident and clear on reboot; only the flash‑write route
persists.

---

## 2. How I emulated it

I reproduced the finding offline on a Linux x86‑64 host with no radio attached.

### 2.1 Environment

* Python 3.14 virtualenv; project dependencies from `requirements.txt`
  (numpy 2.5.5, scipy 1.18.1, matplotlib 3.11.2, bitarray 3.12.5, Pillow 13, qrcode, zxing‑cpp).
  This matches the dependency set recorded in the project's own
  [`proofs/standalone-verification.json`](proofs/standalone-verification.json) (numpy 2.5.5, Python 3.14.x).
* A custom **C‑SKY QEMU** (`qemu-system-cskyv2`, machine `dm32`, cpu `ck803`) built from the pinned
  `csky-qemu` / `dm32uv-qemu` / `qemu` sources with the project's CPU access‑error and DMR‑link patches.
  Two host fixes were needed: install `ninja`, and configure with a clean `PATH` so the build used the
  system `gdbus-codegen` (the Anaconda copy resolved `#!/usr/bin/env python3` to the venv's Python 3.14,
  which no longer ships `distutils`). The DM32 smoke test passes.

### 2.2 Method

Each proof boots a **genuine stock firmware image** (`firmware/dm32-01.01.032-emulator.bin`,
`firmware/dm32-01.01.049-*.bin`), then delivers the **decoded DMR RX frames** into the receive buffer
and lets the firmware's real header/block handlers and natural scheduler run. Control and observation
are over QEMU's gdb stub (`lib/gdb_rsp.py`); the exploit itself is carried entirely by received data.
Critically, **no debugger write is part of the delivery path** — the resident is installed by the
firmware executing attacker data, not by poking memory from the harness.

Success is judged on firmware state, not on the harness: the scheduler idle hook now points at the
staged resident, the resident bytes match, and the intended effect is observed (LED GPIO phases
cycling, framebuffer pixels, the `RCEFLAG` CPS reply, the flash erase/program driver invoked with the
attacker's arguments, etc.).

### 2.3 Results

Run via `python3 demo.py qemu <payload>`:

| Behaviour | Firmware | Observed | Verdict |
|---|---|---|---|
| LED (reassembly) | .032 | idle hook → resident `0x43000`; resident bytes match; LED phases cycle | ✅ |
| LCD `PWNED` | .032 | drawn by stock UI task `TmrHnd`; CPS reply `06 52 43 45 46 4c 41 47` = `RCEFLAG` | ✅ |
| PTT burst | .032 | enters TX then returns to RX; `RCEFLAG` | ✅ |
| HotMic | .032 | sustained TX microphone path, timeout refreshed | ✅ |
| Flash label (apply) | .032 | genuine erase/program driver reached with correct args | ✅ |
| Flash probe (dry‑run) | .032 | read‑only preflight passes | ✅ |
| Flash restore | .032 | restore verified (run in its intended `--already-patched` mode) | ✅ |
| LED | .049 | idle hook redirected; resident bytes match; GPIO cycles | ✅ |
| QR full‑screen | .049 | resident matches; **0 QR pixel mismatches**; QR decodes to the project URL | ✅ |

`python3 demo.py verify` reports `passed: true` over all 40 packet plans, every source‑regeneration
check, and all 11 waveform hashes.

Two routes I did **not** reproduce offline, with reasons:

* **APRS** requires the configured bench radio's codeplug dataflash (SHA‑256 `51b8d7c5…`), which is not
  shipped in the repository (by design). The firmware image it needs is present; only the bench
  codeplug is missing. Its result is recorded in the project's committed proofs.
* `demo.py qemu flash-restore` as‑invoked does not pass `--already-patched`, so on a clean image the
  restore resident correctly finds nothing to restore and never calls the erase routine; the harness
  then times out. Driven directly in the intended mode, the helper passes. This is a CLI wiring gap in
  the demo, not a defect in the finding.

> **Emulation boundary.** QEMU program flash is modelled as ROM, so an emulated flash write reaches and
> exercises the real driver but does not persist; persistence across power‑off is a hardware‑only
> observation and is cited as such in the repository.

---

## 3. A data‑integrity defect: one stale waveform fingerprint

While bringing the offline checks up, `python3 demo.py verify` failed on exactly one payload,
`qr-049` (`payloads/qr-screen-049-replace-bitmap`). The repository pins a SHA‑256 for that payload's
transmit waveform (`transmit.sc16q11`), but regenerating the waveform from the committed packet
produced a different hash.

### 3.1 It is not an environment artefact

The I/Q encoder (`np.convolve` / `np.cumsum` / `np.exp`, rounded to int16) is a plausible source of
cross‑version float drift, so I tested that theory directly:

| numpy | `led-049` waveform | `qr-049` waveform |
|---|---|---|
| 2.0.2 | reproduces pinned hash | differs (same value every time) |
| 2.1.3 | reproduces pinned hash | differs |
| 2.2.6 | reproduces pinned hash | differs |
| 2.5.5 *(repo's recorded version)* | reproduces pinned hash | differs |

Four numpy versions reproduce the structurally identical `led-049` waveform **exactly** and miss
`qr-049` **identically**. The encoder is deterministic; the drift is not version‑dependent.

### 3.2 The packet is canonical; the fingerprint is stale

* The committed `qr-049` packet passes the project's own packet inspector (CRCs, copy targets, redirect
  all valid) and matches its own `frame_bytes_sha256`.
* The recorded physical result, [`proofs/qr-screen-049/hardware-result.json`](proofs/qr-screen-049/hardware-result.json),
  lists the **same packet** (`frame_sha256 b99d02f1…`) and reports `physical_display_success: true` on a
  real DM32.01.01.049 — but it pins the old waveform hash `e696…`.
* The plan's `iq_provenance` is `"recorded IQ hash"` — a manually recorded value, not one re‑derived at
  commit time.

The conclusion: `e696…` is a **render fingerprint of an earlier build** of the same packet that the
current shipped encoder no longer reproduces (at the plan's stated amplitude 0.9 it deterministically
yields `9c4e…`; neither 0.5 nor 0.9 reproduces `e696…`). The exploit **packet never changed** — only
the stored I/Q fingerprint drifted and was never refreshed. Because the project's `.sc16q11` files are
git‑ignored and the release verifier skips absent I/Q with `--allow-missing-iq`, nothing in a checkout
ever re‑derived that waveform, so the drift went unnoticed.

### 3.3 The fix

Re‑pin the recorded fingerprint to the value the shipped packet actually produces (`9c4e094a…`) in the
two places that describe the current artefact:

* `payloads/qr-screen-049-replace-bitmap/plan.json` → `iq.sha256`
* `MANIFEST.json` → `payloads/qr-screen-049-replace-bitmap/transmit.sc16q11`

I intentionally **did not** rewrite `proofs/qr-screen-049/hardware-result.json`: it is a historical
record of what the bench physically transmitted (`e696…`), and the project's rule is to describe
physical RF results accurately. After the fix, `demo.py payload_catalog build all` and `demo.py verify`
both pass, and the emulated `qr-049` proof runs correctly (0 pixel mismatches, QR decodes to the
project URL) — i.e. the fix aligned a bookkeeping hash, it did not change behaviour.

---

## 4. Why I am confident the finding is real

1. **It executes on the genuine firmware binaries.** Every emulated proof runs an unmodified stock
   image and reaches code execution purely from received data, with no debugger writes in the delivery
   path. Nine distinct behaviours across two firmware versions (.032 and .049) succeed.
2. **The amplitude/fingerprint defect does not touch the exploit.** The corruption, the chosen‑write
   primitive, the staged resident and the redirected callback live in the DMR **packet**, which is
   byte‑stable, inspector‑valid, and identical to the packet recorded on physical hardware. The stale
   value is only a stored hash of the radio *waveform rendering* of that packet.
3. **Physical evidence corroborates the emulation.** The repository's recorded hardware results show
   both routes exploiting physical stock `.032` and reassembly exploiting physical stock `.049`,
   including the `qr-049` packet confirmed on a real radio.

**What this report does and does not claim.** It independently reproduces receive‑path code execution
against the real DM‑32 stock firmware images and corrects a data‑integrity bug in one waveform
fingerprint. It does not add a new over‑the‑air measurement, does not establish every version number
between releases, and does not claim a manufacturer backdoor — the finding is memory corruption in
identified firmware.

---

## 5. Manufacturer‑sourced firmware and newer versions

To check the finding against firmware as the manufacturer ships it — rather than only the images
bundled in the repository — I pulled the stock images with `tools/download_stock_firmware.py`. That
tool fetches from the M7OCM/DM‑32UV archive, which re‑hosts three branches including
`Official-Baofeng-downloads` (Baofeng's own firmware zips); every image is pinned to a SHA‑256 in
`firmware/catalog.json` and the download aborts on any mismatch. There is no `baofeng.com` URL in the
tool, so "from the manufacturer" means Baofeng's official files as mirrored and hash‑pinned, not a
live pull from Baofeng's servers.

**Provenance.** The freshly‑downloaded DM32.01.01.049 image (`03107b6f600e…`) is **byte‑identical** to
the repository's `firmware/dm32-01.01.049-update.bin`, so the `.049` emulation in §2 ran on the
manufacturer's own bytes. The DM32.01.01.032 download (`5ee2cb54…`, 872,708 bytes) is the vendor
**update file**; the repository's `dm32-01.01.032-stock.bin` (`df224c5e…`) is a padded full **flash
dump** of the same firmware (the full‑dump hash the README documents).

**Independent static scan.** I built C‑SKY binutils from source (`tools/bootstrap_binutils.sh`,
binutils 2.43.1, hash‑verified) and ran `tools/scan_stock_firmware.py` directly on the downloaded
manufacturer bytes. The scanner disassembles the image and validates the *exact* unchecked‑copy
instruction sequence and both APRS stack layouts before resolving per‑version addresses — no addresses
are assumed. Results, newest first:

| Version (manufacturer bytes) | Unchecked reassembly copy | APRS store (+saved‑PC) | APRS latitude (+saved‑PC) | Resolved handler | Resolved idle‑hook |
|---|---|---|---|---|---|
| DM32.NRFB.01.050 (revised HW, newest) | ✅ verified | ✅ (+116) | ✅ (+52) | `0x3025664` | `0x426e4` |
| DM32.01.L01.048 (official Baofeng, 2025‑08‑22) | ✅ verified | ✅ (+116) | ✅ (+52) | `0x302450c` | `0x426c0` |
| DM32.01.01.049 | ✅ verified | ✅ (+116) | ✅ (+52) | `0x302542c` | `0x426c4` |
| DM32.01.01.032 | ✅ verified | ✅ (+116) | ✅ (+52) | `0x3024fd8` | `0x423fc` |

The scanner derived these addresses with no hints, yet `.032 → 0x3024fd8`, `.049 → 0x302542c` and
`L01.048 → 0x302450c` match the handler addresses published in the project writeup — an independent
corroboration that the scanner and the writeup describe the same code. Both the newest revised‑hardware
build (`.050`) and the newest official Baofeng download (`L01.048`) carry the unchecked reassembly copy
*and* both APRS layouts; the hardware/crypto revisions did not remove the corruption sites.

**Is there anything newer?** A live re‑inventory of the upstream branches (`--refresh`) returned the
same 18 entries / 16 distinct images as the pinned catalog — the mirror has not advanced, and its
newest images are `L01.048` and `.050`. A web search for a 2026 stock release found no confirmed
firmware newer than the `.048`/`.049` generation; one tracker still lists `1.01.048` as current. The
genuinely new 2026 activity is **third‑party open firmware** (P25/NXDN/YSF builds), which is not
manufacturer firmware and is out of scope here. I did not download any unofficial binary that lacks a
pinned hash to verify against.

**Dynamic boundary on newer versions.** For `.050` and `L01.048` this establishes the *vulnerable code
is present and the exploit targets are resolvable* — it is **not** a demonstrated RCE. A running
exploit on those versions would need a payload rebuilt for the resolved addresses
(`tools/build_led_for_firmware.py`) and an emulator or radio that faithfully models those variants; the
bundled QEMU `dm32` machine models `.032`/`.049`, while `.050` is revised hardware and `L01.048` is the
`L01` variant. That port is left as future work.

---

## Appendix — reproduction commands

```sh
# Environment
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# Waveforms + offline verification
python3 tools/payload_catalog.py build all
python3 demo.py verify

# Emulator (custom C-SKY QEMU)
pip install ninja
bash tools/bootstrap_qemu.sh        # configure with a clean PATH if gdbus-codegen fails

# Emulated proofs
python3 demo.py qemu led    --out runs/led-emulation
python3 demo.py qemu screen --out runs/screen-emu
python3 demo.py qemu led-049 --out runs/led-049-emu
python3 demo.py qemu qr-049  --out runs/qr-049-emu
# tx, hotmic, flash, flash-probe likewise

# Manufacturer firmware: download (hash-pinned), re-inventory, scan
python3 tools/download_stock_firmware.py --out runs/manufacturer-firmware
python3 tools/download_stock_firmware.py --refresh --out runs/manufacturer-firmware-refresh
bash tools/bootstrap_binutils.sh            # C-SKY binutils for the scanner
python3 tools/scan_stock_firmware.py \
  runs/manufacturer-firmware/stock-images/DM32.NRFB.01.050-6e7b9b9379b8.bin \
  runs/manufacturer-firmware/stock-images/DM32.01.L01.048-fda860febfcf.bin \
  runs/manufacturer-firmware/stock-images/DM32.01.01.049-03107b6f600e.bin \
  runs/manufacturer-firmware/stock-images/DM32.01.01.032-5ee2cb549792.bin \
  --cache runs/fw-scan-cache --out runs/manufacturer-scan
```
