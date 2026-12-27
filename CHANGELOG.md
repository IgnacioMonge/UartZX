# Changelog

All notable changes to this project are documented in this file. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the
project will follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html)
from its first release.

## [Unreleased]

### Added

- `UART_RX_NEAR_FULL` (`0x08`) in `src/next_core.inc`, `src/next_core_try.inc`
  and the `z88dk` symbols; 1.0.0 defined it only in `src/next_dma_block.inc`.
  It adds no code.
- Optional CPU-only `RX_NEAR_FULL` RX burst leaf
  (`src/next_read_near_full.inc`, `uart_read_near_full`, `34 B` code, `0 B`
  extra RAM) for consumers without hardware flow control or `zxnDMA` (`0x6B`).
  Drains `1..255` (`0 = 256`) bytes at `34 T/byte` in the zero-wait Z80 model
  (`8,821 T` clean 256 B burst) without masking interrupts, and re-samples
  `0x133B` after the burst to catch mid-burst overflow/framing faults. Model
  verified only; physical Next hardware run pending.
- Documented the Next 28 MHz / 2 Mbaud RX budget and wait-state rules in
  [docs/hardware.md](docs/hardware.md#28-mhz-wait-states-and-2-mbaud-rx-budget),
  [docs/hardware.es.md](docs/hardware.es.md#wait-states-a-28-mhz-y-presupuesto-rx-a-2-mbaud)
  and [docs/integration.md](docs/integration.md#simultaneous-next-rx-and-tx)
  against primary FPGA HDL (`b047011`, core `3.02.03`), separating wire time
  (`140 T/byte` nominal), zero-wait Z80 model T-states and core `3.02.03`
  SRAM/Bank 5 read wait states (`+1 T` per memory read cycle).
- [Hardware reference](docs/hardware.md) in English and [Spanish](docs/hardware.es.md)
  covering ZX revisions, Next KS1–KS3 and divMMC variants. The repository
  instructions require checking the hardware before timing or baud changes.
- [Fast divMMC duplex loop](examples/divmmc_duplex_shared.inc) for sustained
  simultaneous RX and TX. On a [physical divTIESUS](docs/divmmc-ab.md#fast-duplex-on-divtiesus-2026-12-12)
  it increased throughput from 8.301 to 9.654 kB/s per direction (+16.30%)
  at 3.5 MHz and 115200 baud. It uses 157 B of code and no extra state.
  The compact 63 B loop remains available with the same calling convention.
  A later change for RX that arrives during a long TX stall keeps the size,
  the 16-poll limit and the steady timing. It has only been tested in
  emulation, with a 2496 T injected delay.
- [Single-launch diagnostic](docs/divmmc-ab.md#single-launch-diagnostic)
  with four matched pairs, pressure checks, RX and TX timing and a preflight
  on the exact snapshot. The PC archives the exchange for offline replay
  and produces HTML, JSON and CSV reports. Git ignores the documented local
  capture folders to keep traffic and network details private. The clock
  calibration charges the whole frame interrupt (106 T); both published runs
  charged 96 T and gave 70,900.9 T per frame instead of 70,908 T. The shorter
  [A/B probe](docs/divmmc-ab.md#comparing-the-duplex-routines) also accepts
  `prepare --shared` to compare both loops on one connection.
- Documented the Classic divTIESUS status-polling comparison, the decision to
  discard the candidate, and the limits of the BridgeZX return-transfer evidence.
  [Hardware result](docs/divmmc-ab.md#status-polling-comparison-2026-12-03)
- `z88dk` libraries that link only what a program calls. Each backend is a
  list of modules, one per driver leaf and one per C function
  (`bindings/z88dk/uartzx_next.lst`, `uartzx_divmmc.lst`, `uartzx_ay.lst`,
  sources in `bindings/z88dk/lib/`): build the list into a library once and
  link it with `-l`. A C program that calls `uartzx_init`, `uartzx_write` and
  `uartzx_read` (`zsdcc`) grows by `88 B` on divMMC, `218 B` on Next and
  `358 B` on AY, against `557 B`, `1457 B` and `872 B` with the single
  objects. The libraries also serve assembly programs built with
  `z88dk-z80asm`: besides the entry points and the core constants, they
  export `UART_DMA_RX_MAX` and the constants of the IM2 leaf.
- `z88dk` C bindings for the AY backend (`uartzx_ay.lst`, `uartzx_ay.asm`),
  with `uartzx_init_keep_mixer()` and `uartzx_esp_set_9600()`. Verified with
  `sccz80` and `zsdcc` (`sdcc_iy`, `sdcc_ix`) on the AY model, not on
  hardware; the tests do not call `uartzx_esp_set_9600()` or the ring
  functions from C. On AY `uartzx_ready()` sees only a second byte already
  held: poll with `uartzx_read()`. `uartzx_ring_drain()` waits up to about
  3.9 ms for each byte with interrupts off, and a byte that comes late
  extends that to about 5.3 ms.
- `uartzx_rx_errors()` on divMMC and AY too; 1.0.0 had it on Next only.
  divMMC, whose UART reports no receive errors, returns `0`. On AY,
  `UARTZX_ERR_RECOVERY` marks a flush that gave up.
- Self-sizing includes for `sjasmplus`: `src/next_auto.inc`,
  `src/divmmc_auto.inc` and `src/ay_auto.inc` assemble the core and, through
  `IFUSED`, only the optional leaves whose entry points the program
  references. The bytes are those of the same leaves included by hand.
- Each routine of the 256-byte ring as a leaf of its own
  (`src/ring256_init.inc`, `_used`, `_free`, `_push`, `_pop`, `_drain`);
  `ring256.inc` still includes them all. The Next IM2 receiver now needs
  `28 B` of common ring code with a single-byte consumer or `53 B` with batch reads.
- `uart_ring_read` (`src/ring256_read.inc`, `42 B`) and `uartzx_ring_read()`
  copy up to 255 queued bytes with one or two `LDIR` spans at 21 T per
  byte plus setup. The consumer publishes its tail after both spans.
- Optional Next divisor tables for 19200, 38400, 460800 and 921600 baud
  (`src/next_baud_<rate>.inc`, `16 B` each): nearest divisors for the eight
  video timings, worst rate error −0.69 % at 460800 and −1.36 % at 921600.
  The z88dk binding exports them as `uartzx_baud_<rate>`. Not validated on
  hardware.
- Optional Next divisor table for 576000 baud (`src/next_baud_576000.inc`,
  `16 B`): nearest divisors for the eight video timings, worst rate error
  −0.79 % (−0.27 % at index 7, 27 MHz). The z88dk binding exports it as
  `uartzx_baud_576000`. Not yet validated on hardware.
- Tests for the above, and three new pins: the exact bytes
  `uart_dma_read_block` writes to the `zxnDMA` port, the stack the IM2 ISR
  uses (`20 B` at most, the interrupted PC included; now stated in its
  header), and the ring on the AY backend.
- A dated survey of other published Spectrum UART drivers in
  [docs/external-comparisons.md](docs/external-comparisons.md#7-survey-of-other-published-drivers-2026-12-07),
  marked as unpinned and unverified against raw source.
- `divmmc_core_try.inc`: the fast divMMC core without the blocking
  `uart_write_fast`, for applications whose only single-byte transmitter is
  `uart_try_write_fast`. Together they take 59 B, 31 B less than with the
  blocking writer and its default failure handler. [Integration](docs/integration.md#includes-abi-and-placement)
- `next_core_try.inc`: the Next core without the blocking `uart_write`, for
  applications whose only single-byte transmitter is `uart_try_write`. With
  `next_try_write.inc` it takes 175 B versus 224 B with the blocking writer.
  [Integration](docs/integration.md#simultaneous-next-rx-and-tx)
- Next `uart_set_divisor` and `uartzx_set_divisor()` take a pointer to a
  single table entry. The 110 T routine never masks interrupts or accesses
  NextRegs. Tests inject an interrupt at every T-state of both baud setters
  after initialization in both cores. `compare_ports.py` now covers the new
  entry, cached timing and the table offset returned by `uart_init` and
  `uart_set_baud` in DE.
- [Next IM2 game example](examples/next_im2_rx.inc) for re-arming after
  batch reads, with tests for residual input, backpressure and RX faults.
  Call `game_im2_service` under DI after empty reads too: it detects framing
  errors even when no byte reaches the FIFO.

### Changed

- Next `uart_set_baud` and `uartzx_set_baud()` reuse the video timing saved
  by initialization. In the Z80 model, a rate change drops from 238 T
  and six port accesses to 163 T and three UART writes with interrupts
  untouched. `next_core.inc` saves 8 B of code. The [NEX probe](docs/next-probe.md)
  formats the ESP rate once at startup. Rebuild with the updated
  `next_vars.inc` or z88dk library. [Custom state layouts](docs/integration.md#next-compatible-adapter)
  need one extra writable byte, `uart_timing_cache: defb 0`.
- divMMC / ZX-Uno `uart_read_block` fills a one-byte buffer in 134 T, down
  from 140 T. At modelled frame delays of 308–312 T, a 256-byte call takes
  90,681 T, down from 96,785 T. The routine grows from 55 to 66 B
  (`divmmc.inc` from 156 to 167 B) and now uses two stack bytes while
  polling for another byte.
- Next `uart_read_block` (57 B, up from 44 B) fills a one-byte buffer in
  110 T and drains queued bytes at 61 T per byte, down from 73 T.
  `uart_read_block_now` takes 64 T per byte (previously 66 T, +1 B).
  `uart_write_block_fast` (80 B, up from 49 B) sends one byte in 144 T
  (previously 141 T) and loops in 117 T per pair with space in the FIFO,
  checking status before each byte. Empty sends without a
  latched failure now take 47 T instead of 19 T. Tests cover 65,535-byte
  sends and 32 KiB per direction at 2 Mbaud with 480 B already queued in
  RX. [Modelled timings](docs/design.md#block-and-ring-costs) exclude
  hardware waits.
- The [common RX ring](docs/design.md#block-and-ring-costs) shrinks from
  134 to 113 B and Next's fast drain from 72 to 55 B. The fast drain no
  longer needs `ring256.inc`. Both drains return in 43 T on a full ring. A
  successful push takes 96 T and a pop takes 84 T. An empty pop now takes
  44 T, up from 35 T. Tests cover interrupts during copies, full and
  wrapped rings, and RX errors at the page boundary.
- Smaller C boolean returns save one byte per linked wrapper. Both library
  and whole-object tests now cover divMMC and Next with `new`, `sdcc_iy`
  and `sdcc_ix`.
- Next `uart_write` handles its first status sample in the loop that takes
  the later ones, which saves 9 B wherever `next_core.inc` is used. A byte
  with room in the TX FIFO still takes 128 T. If that sample shows a full
  FIFO or a new RX error, the call takes up to 50 T more, with the same
  number of samples before it gives up. The deepest stack is still 12 bytes.
  `uart_tx_idle` (18 B) and the AY `uart_flush` (36 B) save 2 B each; the
  first takes 77 T instead of 67 T when TX is idle.
- `uart_dma_read_block` (`src/next_dma_block.inc`) shrinks from `123 B` to
  `88 B`, and its code around a burst from 559–573 T to 529–542 T. The fixed
  register values go out with `OTIR`, which changes only the high address
  byte of port `0x6B`; the core does not decode it. The bytes written and the
  results equalled the 1.0.0 routine in a one-off run of 2000 random cases,
  which is not kept in the repository; the suite pins the bytes. The new
  code has not run on hardware.
- `src/next_im2_ring.inc` shrinks from `93 B` to `71 B`, and the handler
  takes 533 T for one byte, down from 844 T. It no longer writes NextReg
  `0xCA`, which in the core HDL clears only the software status bits and
  does not affect the next interrupt. A program that reads bits 0–1 there
  now finds them set until it clears them. The new code has not run on
  hardware.
- `uart_esp_set_9600` (`src/ay_speed.inc`) shrinks from `350 B` to `87 B`.
  The port values of a character are built on the stack during the previous
  stop bit instead of being stored. The call now keeps interrupts off for
  22,452 T (6.4 ms at 3.5 MHz; 8802 T before) and uses `12 B` of stack. Its
  writes go from port `0xBEFD` down to `0xB5FD`, which the AY
  [decodes as its data port](docs/hardware.md#classic-zx). Bit timing and
  register contract are unchanged.
- The single objects `uartzx_next.asm` and `uartzx_divmmc.asm` are now made
  of the library modules and include every one of them, the new tables and
  ring routines too. Compared with 1.0.0, the same C program grows by
  `87 B` on Next and `40 B` on divMMC. Link the library to omit unused code.
- The bindings export the assembly names (`uart_*`, `UART_*`, `NEXTREG_*`)
  as public symbols; 1.0.0 exported only `_uartzx_*`.
- The READMEs (four languages), `bindings/z88dk/README.md`,
  `docs/integration.md` and `docs/design.md` describe the above with
  measured sizes.
- The [NEX probe](docs/next-probe.md) uses 33 to 65 B less depending on the
  variant: its line comparison loads the buffer address itself, it prepares
  the fast rate once and, except in the block comparison, the driver
  routines it includes are smaller. The padded image keeps its size.
- The installation commands in the four READMEs and the
  [dependency guide](docs/dependency-integration.md) pin `6545806` instead of
  `101f7e0`, which has the code of 1.0.0 and lacks the `z88dk` library lists
  and the leaves added since.

### Removed

- `bindings/z88dk/uartzx_common.inc`: its wrappers are now separate modules
  in `bindings/z88dk/lib/`. A build that included that file directly must
  link the library or one of the single objects.

### Fixed

- Restored the Next `uart_write_full` label and retry operand used by
  BridgeZX to extend the TX wait when the ESP uses RTS. The optimized
  writer keeps its size, cycle counts and original retry limit.
- [design.md](docs/design.md) gave 351 bytes for the complete Next backend
  with its state; 1.0.0 took 356. A regression test now checks the size range
  that the READMEs give for the full drivers with `send.inc`.
- Two interrupts could restore the NextReg selector after the wrong register
  had supplied the Next baud index. Both cores now protect the timing read
  in `uart_init` and on first use of `uart_set_baud` with zeroed state.
  Initialize before enabling interrupts to avoid masking a short IRQ pulse
  during the 46 T read. Tests cover every 14-bit encoding and all starting
  phases of a 122 T interrupt period.
- Classic tests and documentation now distinguish simulated delays from
  fixed ZX clocks. Next baud examples use the actual video timing index
  even on HDMI.
- The block-send regression now counts arrivals through RET and the next
  RX attempt. At 2 Mbaud and 28 MHz with empty FIFOs, the model leaves
  only 3 T to spare after 574 fast TX bytes. At 575 bytes RX overflows.
  The integration guide documents this boundary and the stack space
  needed if the TX FIFO fills.
- The [polling example](examples/game_frame_loop.inc), the
  [integration guide](docs/integration.md#polling-and-interrupt-driven-games)
  and the READMEs now distinguish paced messages from continuous RX and
  separate polling from IM2. On divMMC / ZX-Uno a call usually moves one
  byte per direction, about 50 B/s at one call per 50 Hz frame. On the Next,
  one drain per frame cannot handle 2 Mbaud without flow control. The Next
  ring recipes include the required `next_read_block_now.inc` and use the
  measured batch-reader sizes.
- The four READMEs and the integration guides asked for `-I <dir>`, which
  `z88dk-z80asm` rejects; they now write `-I<dir>`. The Classic recipe of
  the READMEs names `divmmc_fast.inc`, the file its 88 B belong to:
  `divmmc_fast_open.inc` runs into whatever follows it. The totals row says
  what it leaves out and a second one adds the ring, DMA and IM2 leaves.
- The z88dk header and guide explain how to avoid hanging in
  `uartzx_esp_reset()` with the ESP and expansion bus held in reset.
  Enable interrupts first. The routine counts 25 interrupts, so additional
  sources shorten the hold below the expected 25 video frames.
- The Next battery build of the [NEX probe](docs/next-batch.md) counted
  bytes received between the four `CIPSEND` payloads of a chunk as RX/TX
  overlap, so it could report overlap where there was none. It now counts
  inside the payload loops only. The published run keeps its figures, with a
  note; its integrity checks are not affected.
- The [NEX probe guide](docs/next-probe.md) lists the five rates the probe
  tries. With the ESP at any other it stops without a report.
- [examples/classic_uart.inc](examples/classic_uart.inc) lost its loop count
  if the application's `_frame_wait` changed B, as a C function may.
- The IM2 header and the [integration guide](docs/integration.md#polling-and-interrupt-driven-games)
  state that `uart_im2_disable` does not cancel a request already latched.
- `tools/compare_ports.py` flags removed includes and changed files in
  `src/` with no directly sampled entry point, including the frame-wait
  reset even when both individual reset controls were exercised.
- A batch test of the probe collector failed at times with
  `BrokenPipeError`, depending on which side closed the socket first.
- The headers of `next_core.inc`, `next_im2_ring.inc`, `next_reset.inc` and
  `next_esp_reset.inc` state which NextReg each routine leaves selected.
- The [external comparisons](docs/external-comparisons.md) and the
  [baseline review](docs/baseline-review.md) no longer present as current what
  has changed since: the size of `uart_tx_idle`, the AY transmit loop, the
  IM2 receiver, the Next flow control and a backlog already settled.

## [1.0.0] - 2026-12-02

### Added

- GitHub Actions CI workflow (`.github/workflows/ci.yml`) running the full
  unit-test suite (`z88dk/z88dk:20261130` + `sjasmplus v1.23.1` + `z80==1.2.0`),
  `git diff --check`, and automated documentation verification
  (`tools/check_docs.py`).
- Streamlined landing documentation with verified 4-language parity
  (`README.md`, `README.es.md`, `README.fr.md`, `README.de.md`).
- Optional Next Hardware IM2 UART0 RX ring ISR (`src/next_im2_ring.inc`, `93 B`,
  `0 B` extra RAM) with Early-RETI (`di; call uart_im2_early_reti` before
  draining, exit `ei; ret`), eliminating the `im2_peripheral.vhd` rising-edge
  blind window at 2 Mbaud while bounding `NextReg 0xCE`-interrupted `zxnDMA`
  bursts without flow control and checking `uart_rx_errors` alongside ring
  capacity on manual re-arm. Verified in unit tests and on a physical ZX
  Spectrum Next (`core 3.02.04`, 2 Mbaud RTS/CTS: `4096 B` paced 50 Hz with
  `291` IRQs / `0` rearms, `0` errors; `16384 B` floods at `47.06 KiB/s`, `0`
  errors).
- Optional Next `zxnDMA` RX-only burst helper (`src/next_dma_block.inc`,
  `123 B`, `0 B` extra RAM) via `uart_dma_read_block` (`384 B` bursts when
  `RX_NEAR_FULL` is set), verified on Next `core 3.02.04` (`16384/16384 B`, `38`
  DMA bursts, `0` errors). `zxnDMA` TX to port `0x133B` is intentionally
  omitted after live Next `3.02.04` hardware runs proved DMA writes re-transmit
  stale TX FIFO BRAM contents across all timing/direction variants (use CPU
  `uart_write_block_fast`).
- Optional 256-byte RX ring (`src/ring256.inc`, `134 B`; `src/next_ring256_fast.inc`,
  `72 B`; `src/ring256_vars.inc`, `3 B`), verified on Next `core 3.02.04` at
  2 Mbaud (`16384/16384 B`, `0` errors, `80.0 KiB/s`).
- Tested `z88dk` C bindings (`bindings/z88dk/uartzx.h`, `uartzx_next.asm`,
  `uartzx_divmmc.asm`) verified across `sccz80`, `zsdcc_iy`, and `zsdcc_ix`.

- One-launch Next block-driver comparison (`next_probe.py build --blocks`).
  The same NEX measures separate RX and TX at two UART rates with identical
  16 KiB loads. The hardware run verified all 256 KiB and showed no
  throughput gain that justified adopting the larger candidate routines.
  [Hardware result](docs/next-probe.md#block-comparison-on-2026-12-01)
- One-launch Classic divTIESUS hardware comparison at 3.5 MHz. A 48K
  snapshot times separate and interleaved RX/TX with identical 8192-byte
  payloads in both directions. On the physical Spectrum the interleaved
  transfer took 48 frames versus 95 for separate TX/RX (49.47% less time).
  Both endpoints verified every byte in both phases.
  [Hardware result](docs/divmmc-ab.md#hardware-result-2026-12-01)

- Optional divMMC / ZX-Uno `uart_try_write_fast` attempts an L-input send
  with one status sample. Its flags distinguish a previous failure from a busy
  UART and report pending RX on busy. A sole reader with room can take the
  held byte via `uart_read_sampled` without another status sample. The 25-byte
  include uses existing RAM and preserves the TX failure latch.
  A bounded duplex example services RX between attempts and respects buffer
  capacity. Tests cover port accesses, failure states, retries and both assemblers.
- Optional Next `uart_read_block_now` returns on the first empty RX sample, so
  a duplex caller can resume TX after a partial read. It uses the same buffer
  bounds and RX error latch as `uart_read_block`. The include adds 29 code
  bytes and uses the existing state.

- Consumer dependency guide: pinned Git submodules, recursive clones, direct
  source includes, an explicit Git update-check target, application CI, license
  packaging and rollback. The README recommends this approach for maintained
  applications; adoption remains a consumer decision.

- Standalone Next diagnostic NEX and a dependency-free host collector for
  unattended, run-matched TCP telemetry: RX loss/backpressure and verified TX
  patterns at 115200 and near 2 Mbaud, board-gated flow selection, bounded waits,
  structured logs, CPU/protocol and loopback tests, and operating instructions.
  One real Next run verifies lossless paused RX with flow at both rates,
  overflow in the no-flow controls and exact TX patterns in all four rows.
- Optional sustained-duplex probe build: timed phases at both Next UART rates,
  concurrent host traffic, incremental RX service during AT/TX waits, per-chunk
  integrity and overlap checks, and accumulated telemetry with bounded waits.
  Five minutes per rate on a real Next completed all 1492 chunks without
  integrity/UART errors, with RX/TX overlap measured in every chunk.
- One-launch Next validation battery with symmetric traffic, CPU and 50/60 Hz
  cases, planned fault/recovery checks and two-hour endurance; the collector
  validates the complete manifest, reconnects for planned TCP resets and keeps
  Windows awake temporarily. Integration guidance now distinguishes no-flow
  FIFO budgets from explicitly negotiated hardware flow.
  Reconnection requires fresh pattern data; missing/reordered AT notices remain
  diagnostic. Recoverable failed cases are retained while later cases run, and
  initial connection wait does not consume the active test budget.
  The completed hardware battery passes 44/44 cases, including all four CPU
  selections, both frame modes, injected recovery checks and over two hours of
  symmetric endurance with 169443328 B of verified payload.
- Ready-to-include Next duplex flow selection, with 115200/2 Mbaud support,
  immediate TX, bounded recovery and wire-idle query: 387 code/read-only bytes
  and two separately allocated state bytes. Both assemblers and a separate-object
  link verify the selection; individual leaves remain available.
- Optional Next `next_flow.inc`: `uart_flow_enable` / `uart_flow_disable`
  change only the ESP UART's hardware-flow bit and restore the previous
  ESP/Pi selection without rewriting divisors. The 32-byte leaf preserves
  interrupt state, adds no writable state, and keeps board/ESP negotiation
  in the caller. Tests cover frame/selection isolation, live traffic and
  error preservation, interrupts, both assemblers and independent linking.
- Optional Next `uart_tx_idle` query (20 code bytes) that checks final serial
  completion while retaining RX errors, and effective-rate metadata for both
  fast baud modes (32 read-only bytes), without new writable state or core cost.
- Detailed, version-pinned comparisons with NextSync, z88dk AY, UART.DRV/ESPAT,
  NXtel, newt and Moon Rabbit ZX, including local extracted-routine experiments
  and explicit limits on hardware, OS, parser and complete-build evidence.
- Optional Next `uart_flush_budget` with a caller-owned total sample budget,
  independent of the quiet window, and `uart_try_write` with one status sample
  and retryable busy distinct from the existing TX failure latch. Both retain
  RX error capture and interrupt state, cost 51/32 code bytes, add no state,
  and leave the core and compatible full Next include unchanged.
- Portable one-step RX example for all three backends, assembled and executed
  in tests; integration contracts cover AY cache-only readiness, interrupt
  behavior and the divMMC flush's fixed-poll guarantee.
- Selectable `<backend>_core.inc` and optional ready, flush and block-read
  includes, plus independent string/block send helpers and AY mixer-preserving
  initialization. Compatible duplex cores emit 77/204/332 code bytes and 1/2/3 state
  bytes for divMMC/Next/AY; omitted helpers emit no code or state. Bounded TX,
  fail-stop, RX error capture and Next's initial 115200 configuration remain
  mandatory. README tables and separate-object link tests record the costs.
- Optional Next reset assert/release controls without HALT or boot waits,
  preserving interrupt enable state; the compatible frame-wait reset shares
  them. The ESP reset also resets the expansion bus.
- Fast divMMC L-input entry preserving E/HL for Classic's real inline callers,
  with an optional A-input preserving adapter and one shared TX algorithm.
  The complete Classic specimen is 88 B and 143 T-states with TX ready,
  reuses its shared state byte and adds no TX stack use; it keeps ten frame
  waits and 512 bounded startup reads. Both assemblers and separate-object
  links verify the selections; instruction-level UART model tests cover
  registers, flags, stack, failure paths and one-shot disconnect effects.
- `src/divmmc_fast_open.inc`: the fast divMMC core without its final jump,
  for a failure destination assembled right after it: 65 B with the default
  latch instead of 68. `divmmc_fast.inc` is the same code ending in the jump;
  a test keeps the two alike, and the compatible core is built on the open
  one.
- Assembly-time divMMC first-time TX failure destination, with a default
  state-1 latch. One shared-state check rejects later sends in states 1/2
  without I/O or repeated effects; Classic can jump directly to its existing
  disconnect/SNTP handler without a second gate or indirect call.
- Integration guide with tested SpecTalkZX fast/compatible adapters, shared TX
  failure state preserving 0/1/2 transitions and disconnect effects,
  application-owned raw RX recovery, and a Next RX/TX scheduling budget.
  Regressions reproduce overflow with 128 RX bytes pending during 512-byte
  TX and exercise bounded RX service between sends at several line/CPU rates.
- Canonical divMMC/ZX-Uno driver (`src/divmmc.inc`), redesigned from the five
  application drivers and the ZX-Uno core HDL: lean status-only read,
  non-consuming `uart_ready`, bounded `uart_write` with a failure latch,
  fixed-length `uart_flush` and a bulk `uart_read_block`. No RX cache and no
  dependence on the interrupt setup. The feature ledger is in
  `docs/design.md`.
- Canonical Spectrum Next driver (`src/next.inc`), redesigned from the five
  application drivers and the Next core HDL: every status read keeps the
  receive error bits, reads refuse a damaged stream until `uart_flush`
  (`uart_read_raw` opts out), bounded `uart_write` with a failure latch,
  quiet-window `uart_flush` that reports when it gave up, bulk
  `uart_read_block`, `uart_set_baud` that
  never forces interrupts on, and `uart_esp_reset`. Baud tables for 9600,
  57600, 230400, 1152000 and 2000000 are optional 16-byte files
  (`src/next_baud_*.inc`).
- `src/send.inc`: `uart_write_string` and `uart_write_block` for every
  backend.
- Shared contract: a program that keeps its own fault latch may copy a
  failed `uart_write` into it and clear `uart_tx_failed`, taking over the
  rule that a command is never sent with holes, and on the Next move
  `uart_rx_errors` into it and read through `uart_read_raw`, taking over
  the rule that a damaged stream is never delivered (`docs/design.md`).
- Canonical AY bit-banged driver (`src/ay.inc`), redesigned from the
  NetManZX and BitStream drivers and the netman-zx original: unchanged
  timing of the data bits, a known port level after `uart_init`, CTS raised on every exit,
  `uart_read` that preserves DE and HL, `uart_write` that preserves A and
  returns CF=0, `uart_ready`, `uart_flush` and `uart_read_block`. Init no
  longer waits or sends anything. A line that keeps pulsing after a byte can
  no longer hold `uart_read` with interrupts off, as it could in the
  application drivers. A byte the ESP starts just as a read gives up, up to
  1.5 bit times after CTS rises, is received; the NetManZX driver loses it or
  reads it from its middle on the next call. The loops that send and sample
  the bits are shorter code than netman-zx's with every port access on the
  same T-state, checked by running both under the same line waveforms
  (`tools/compare_ports.py`) and by a test of one two-byte read; the core is
  332 bytes and `uart_write` uses 8 bytes of stack.
- AY stop-bit check: a received byte whose stop bit reads low is dropped
  and latches `UART_RX_FRAMING` in `uart_rx_errors`, and `uart_read` then
  reports nothing until `uart_flush`, as on the Next (`uart_read_raw` opts
  out). A line held low no longer reads as a run of `#00` bytes.
- `uart_init_keep_mixer` (AY): sets only the port A bit of the mixer, so
  music keeps its tone and noise settings; `uart_init` still writes `#FC`.
- `src/next_write_block.inc` (optional): `uart_write_block_fast`, the Next
  block send with the same checks as `uart_write_block` in 77 T-states a
  byte instead of 183, counted without the Next's wait states: on those
  counts it outruns 2000000 baud at 28 MHz, where 183 does not.
- `src/ay_speed.inc` (optional): `uart_esp_set_9600` sends the persistent
  `AT+UART_DEF=9600,8,1,0,2` at 115200 baud, as the netman-zx original did.
  The counted loops in NetManZX and BitStream sent it at a rate no ESP reads.
- One source per backend for both sjasmplus and z88dk-z80asm, with code and
  state in separate files.
- `tools/compare_ports.py`: runs the drivers of a Git revision and of the
  working tree on the same random calls and device behaviour, and reports
  any difference in port accesses, results, state or interrupt state; on the
  AY also in the T-state of each access, for any `UART_BIT_DELAY`.
- Tests: both assemblers must produce the same bytes for each backend
  (`tests/test_assembly.py`), and the drivers run on the Python `z80`
  emulator: divMMC and Next against UART models built from the HDL
  (`tests/test_divmmc.py`, `tests/test_next.py`), AY against a model of the
  AY port with every bit placed in T-states (`tests/test_ay.py`). Both README
  examples are assembled and run too, the z88dk one with code and state
  linked to separate addresses (`tests/test_readme.py`). The emulator
  harness raises the frame interrupt every 69888 T-states and counts its
  acceptance, so the `uart_esp_reset` hold is checked against 25 real
  frames.
- Documented limits: on the Next, `uart_write_block` reads no input while it
  sends, so with flow disabled and the same rate both ways input is lost past
  575 bytes at 115200 baud and past 391 at 2000000 baud and 28 MHz; `uart_esp_reset` also
  resets the expansion bus; `docs/design.md` gives the worst rate error of
  each divisor table, 3.57 % at 2000000 baud over HDMI. On the AY, 9600 baud
  is the only rate the tests check.
- The versions of the NetManZX, NetChessZX, BridgeZX, SpecTalkZX and
  BitStream drivers the design was compared against, and the revisions of
  the Next, ZX-Uno and divTIESUS hardware sources the drivers were checked
  against (`docs/sources.md`).
- Provenance note in the README: the AY receive polling loops and all its
  bit timing come from netman-zx, which publishes no licence, and no
  permission from its author is recorded.
- MIT licence.
- Baseline review comparing the application drivers, checked against the
  Spectrum Next port documentation and the ZX-Uno UART HDL
  (`docs/baseline-review.md`).
- Project rule: every driver is Z80 assembly, with no driver logic in C.

### Changed

- Next checks the clean FIFO status first on TX and RX. Queuing one byte costs
  128 T-states (previously 152), and sustained block RX takes 78 T-states per
  byte (previously 89). With space in the TX FIFO, the generic block sender
  drops from 218 to 183 T-states per byte and the fast sender from 101 to 77.
  Error bits are still captured on every status sample.

  On a real Spectrum Next, both `6c318a4` and `8902dea` passed all 44 cases
  in the same battery. From `6c318a4` to `8902dea`, sustained payload
  throughput increased from 7.191 to 7.243 kB/s at 115200 baud (+0.73%)
  and from 15.762 to 16.684 kB/s at 2 Mbaud (+5.85%). These rates apply
  to both TX and RX during simultaneous transfers, measured over 12
  five-minute phases per rate and commit.
  [Commit comparison](https://github.com/IgnacioMonge/UartZX/compare/6c318a4...8902dea)
- All three backends advance the shared block sender in 11 fewer T-states per
  additional byte. On divMMC, a 256-byte read at 115200 baud takes about 356
  T-states per byte instead of 361 in the 3.5 MHz model. AY readiness with an
  empty cache takes 28 T-states instead of 49 on a healthy stream. A clean
  cached byte takes 52 instead of 49. The full divMMC, Next and AY drivers
  change by −2, +2 and +1 code bytes respectively, with the same RAM usage.

- Existing backend and `send.inc` paths now compose the selected source
  leaves with the same entry points and transport ABI. z88dk full-include
  builds must add the UartZX `src` directory to their include search path.
  No consumer is migrated automatically.
- Documented ZX-Uno interrupt ownership of the shared register selector,
  ESP selection for Next baud changes, and bounded recovery during slow RX or
  stalled TX. The Next tests now model independent 17-bit ESP and Pi divisors.
- Full Next code shares interrupt-state-preserving reset controls (349 code
  + 2 state bytes); minimal builds omit all reset code. AY full code is 435
  bytes.
- Compatible divMMC core/full includes retain all public entries and register
  contracts through the optional A adapter. Sharing the L-input algorithm
  costs 2 additional code bytes, 30 T-states and 2 temporary stack bytes for
  compatible A-input TX (77/156 B code, 228 T-states, 6 B internal stack).
  Fast Classic omits this adapter and replaces the previous 116 B/256 T
  integration with 88 B/143 T. The default nonzero failure value is now 1
  instead of 0x41; existing nonzero states remain unchanged on later sends.

### Fixed

- Next `uart_set_baud` now reads the video timing under an interrupt mask if
  all 256 attempts lose the NextReg selection. This prevents a wrong baud
  divisor during initialization or rate changes and preserves the caller's
  interrupt state.
- Both AY initializers preload TX and CTS high before enabling output. An ESP
  with data queued now holds its first byte until the driver is ready to read.
  Both leave port A (R14) selected so existing consumers can read or write
  the pins immediately. The regression exercises direct I/O and first-byte RX.
- AY raw reads now retain pending recovery when either stop bit is bad.
  `uart_rx_errors` reports both recovery and framing (`0xC0`).
- Both Next flush routines restart their 2048-sample quiet window on a new
  framing or overflow error, including when the RX FIFO is empty. The normal
  flush counts each active sample once toward its limit. On exhaustion it
  keeps any framing error and sets the overflow bit. The budgeted flush
  still counts every sample.
- The divMMC integration example now requires a complete AT `OK` line within
  a bounded wait. Tests cover an absent interface on a 48K floating bus,
  where display data can make a write report success.
- The quick Next probe rejects RX/TX lengths that differ from its fixed
  workload and records the received bytes on a TX mismatch. All probe
  modes send DONE before shutting down the ESP server, since some firmware
  closes the active connection during shutdown. The collector requires both
  end of stream and a refused connection to the diagnostic port.
- An incomplete AY flush now latches `UART_RX_RECOVERY` (`0x80`), clears its
  second-byte cache and blocks normal RX until a later flush completes or
  initialization clears it; clean over-budget streams and stuck-low lines
  both retain the recovery requirement.
- AY test model now applies R7's port direction to TX/CTS and RX reads,
  including latch writes during input mode and direction changes by music.
  Regressions cover these cases, Next recovery under drip input, and RX
  service during stalled TX using the immediate write primitive.

[Unreleased]: https://github.com/IgnacioMonge/UartZX/compare/v1.0.0...main
[1.0.0]: https://github.com/IgnacioMonge/UartZX/releases/tag/v1.0.0
