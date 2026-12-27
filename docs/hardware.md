# UartZX hardware reference

**English** · [Español](hardware.es.md) · [Classic ZX](#classic-zx) · [Spectrum Next](#spectrum-next) · [divMMC](#divmmc) · [Before measuring](#before-measuring)

**Identify the host and the interface separately.** Stock ZX Spectrum
machines have fixed CPU clocks. In UartZX the 3.5, 7, 14 and 28 MHz CPU
matrix belongs to the Next. A divMMC identifies the storage interface.
Check which serial hardware is fitted before choosing a driver.

| Host and fitted peripheral | Driver and initial rate | What sets the limit |
|---|---|---|
| ZX with a ZX-Uno compatible UART on divTIESUS Maple | `divmmc`, fixed 115200 baud | Peripheral clock and ESP CTS |
| ZX with a storage-only divMMC | No serial driver for the card alone | Look for a separate interface |
| ZX with AY port A and a compatible ESP adapter | `ay`, 9600 by default | CPU clock, contention and wiring |
| Next with ESP on UART0 | `next`, 115200 after `uart_init` | Board, core, register `#11` and ESP configuration |

## Classic ZX

**3.5 MHz is the nominal Classic benchmark clock.** PAL 128K machines
have a slightly different fixed clock. Selecting 48 BASIC on a 128K
retains the board's clock and video timing. The 48K ULA derives the
CPU clock from a 14 MHz crystal and can stall the CPU for shared accesses.
[ZX Spectrum service manual](https://spectrumforeveryone.com/wp-content/uploads/2017/08/ZX-Spectrum-Service-Manual.pdf) · [+3 hardware manual](https://worldofspectrum.org/ZXSpectrum128%2B3Manual/chapter8pt30.html)

| Reference profile | Fixed CPU clock | T/line × lines | T/frame | T/byte at 115200, 8N1 |
|---|---:|---:|---:|---:|
| PAL 16K, 48K and Spectrum+ | 3.5000 MHz | 224 × 312 | 69888 | 303.82 |
| PAL 128K, grey +2 | ≈3.5469 MHz | 228 × 311 | 70908 | 307.89 |
| PAL +2A, +2B, +3 and +3B | ≈3.5469 MHz | 228 × 311 | 70908 | 307.89 |
| 48K NTSC, emulator profile | 3.5275 MHz | 224 × 264 | 59136 | 306.21 |

The [libspectrum timing profiles](https://github.com/fuse-emulator/libspectrum/blob/master/timings.c) give about 50.08 and 50.02
frames/s for the PAL families. One T-state is one CPU clock period. With
8N1 each byte occupies 10 bits, so `T/byte = 10 × CPU_Hz / baud`. This gives
the ideal wire time. Service latency also depends on polling, waits,
interrupts and flow control.

### Models, boards and memory

| Family | Identifying features | Implications for software |
|---|---|---|
| Spectrum 16K/48K, Issues 1 and 2 | 16 KiB ROM. Issue 1 carries the extra 32 KiB on a daughterboard. Issue 2 has space for it on the main board. | A 16 KiB machine has RAM only at `#4000–#7FFF`. An example requiring `#8000` or a 48K snapshot needs expansion. |
| 48K and Spectrum+, Issues 3, 3B, 4A, 4B, 4S, 5 and 6A | ULA, video and RAM logic vary. The + changes the case and keyboard. Some boards appear in both cases. | With 48 KiB, `#8000–#FFFF` is free of screen contention. No built-in AY. |
| Original Spectrum 128, “Toastrack” | Spanish versions 2 and 2-1, then 6K, 6U and 9G. 128 KiB RAM, 32 KiB ROM, AY, RGB, RS-232/MIDI and optional external keypad. | `#7FFD` selects the upper bank, screen, ROM and paging lock. Banks 1, 3, 5 and 7 are contended. |
| Grey +2 | Z70500/0500 and Z70700. Built-in cassette and two Sinclair joystick sockets. | Shares the original 128 paging and contention model. |
| Black +2A / +2B | Z70830 on some +2As and Z70833 on +2A/+2B. Cassette, Amstrad ASIC and 64 KiB ROM. | Adds `#1FFD` and all-RAM configurations. Banks 4–7 are contended. |
| +3 / +3B | Z70830 and Z70835. 3-inch floppy drive, disk controller, +3DOS and 64 KiB ROM. | Same memory family as the +2A. System and disk calls can change the map. |

Compare the board marking with the [revision photographs](https://www.spectrumforeveryone.com/technical/zx-spectrum-models/) and
[original schematics](https://spectrumforeveryone.com/technical/zx-spectrum-pcb-schematics-layout/). For connectors and regional variants see
the [128 technical manual](https://worldofspectrum.net/pub/sinclair/technical-docs/ZXSpectrum128K_TechnicalManual.pdf) and [+2B/+3B service manual](https://worldofspectrum.net/pub/sinclair/technical-docs/ZXSpectrum128%2B2b-%2B3b_ServiceManual.pdf).
[+3e](https://worldofspectrum.org/zxplus3e/whatis.html) is a storage ROM modification. Record ROM, language and
board separately.

**Two contention details affect serial code.**

- In the normal 128K map, bank 5 starts at `#4000`, bank 2 at `#8000` and
  the selected bank at `#C000`. Screens use banks 5 and 7. The early 128
  technical manual groups banks 4–7 as shared. For the 128 and grey +2 use
  odd banks as in [Fuse's 128/+2 implementation](https://github.com/fuse-emulator/fuse/blob/master/machines/spec128.c).
  The [+2A/+3 implementation](https://github.com/fuse-emulator/fuse/blob/master/machines/specplus3.c) uses 4–7 and changes I/O waits.
- For the [AY driver](../src/ay_core.inc), keep code, data and stack in
  `#8000–#BFFF` in the normal map. On 128/grey +2 keep an uncontended bank
  at `#C000` too, as access to `#FFFD` can be delayed. The driver shares
  mixer R7 and port A R14 of the AY (`#FFFD`/`#BFFD`). The CPU generates bits
  in software without a FIFO. At 9600 baud the two PAL profiles give
  364.6 or 369.5 T/bit. The ESP must honour CTS. Coordinate audio and
  interrupts with the [driver contract](design.md).
- The optional [speed command](../src/ay_speed.inc) writes the AY data port
  at `#BEFD` down to `#B5FD`. The [128 decodes only A15, A14 and A1](https://worldofspectrum.org/faq/reference/ports.htm)
  for it, and [Fuse 1.5.7](https://sources.debian.org/src/fuse-emulator/1.5.7%2Bdfsg1-4/peripherals/ay.c) gives the +3 the
  same mask (`#C002`). These are published sources, not a measurement: check
  any add-on that claims one of those addresses.

Classic video uses 256 × 192 pixels, 8 × 8 attribute cells and 6912 bytes
per screen. The ULA handles keyboard, tape and beeper through `#FE`.
Serial I/O on the 128 family shares the AY with sound. Check the adapter
and its signals before using it with an ESP.

**Variants needing their own profile.** The [Inves Spectrum+](https://trastero.speccy.org/cosas/manuales/Manual_Inves%2B.pdf)
has a joystick interface that can clash with another Kempston. PAL Timex
TC2048 and TC2068 machines use the SCLD. The [NTSC TS2068](https://www.retromaniek.pl/wp-content/uploads/2019/09/Timex-Sinclair-2068-Technical-Manual-best.pdf) has
its own memory and port layout. Classify clones, accelerators and FPGA
cores such as ZX-Uno separately. Z80 compatibility and the UART interface
alone cannot establish clock, contention or memory layout.

## Spectrum Next

The campaign name and the PCB issue follow different numbering schemes.
Read the low nibble of NextReg `#0F`. Machine ID `#00`, core version `#01`
and `#0E` and compatibility mode `#03` describe different properties.
[SpecNext board IDs](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/nextreg.txt#L216-223) · [Campaign to PCB mapping](https://www.specnext.com/latestdistro/)

| Campaign or revision | PCB / ID | FPGA and flash | Physical memory and storage | ESP flow control |
|---|---|---|---|---|
| TBBlue and early prototypes | TBBlue 1.2, Issue 0 and 1 | Development designs | The first design had 512 KiB, VGA/RGB and one joystick | Identify the prototype first |
| KS1, including board-only kits | Issue 2 / `0` | Spartan-6 XC6SLX16, 128 Mbit | 1 MiB expandable to 2 MiB. SD, with dual-reader upgrades available | [Issue 2](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_top_issue2.vhd#L2385-2389) lacks the pair of handshake lines on later boards |
| Revision defined by the core | Issue 3 / `1` | Spartan-6 XC6SLX16, 128 Mbit | Check the individual board | UartZX skips flow tests on this ID |
| KS2, marketed as Issue 2 | Issue 4 / `2` | Artix-7 XC7A15T, 256 Mbit | [2 MiB SRAM](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_top_issue4.vhd#L45-52) on one chip. SD reader | [Issue 4 pins](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_pins_issue4.xdc#L636-640). Physical UartZX run recorded |
| KS3, marketed as Issue 3 | Issue 5 / `3` | Artix-7 XC7A35T, 256 Mbit | [4 MiB SRAM](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_top_issue5.vhd#L45-52). Internal and external SD | [Issue 5 pins](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_pins_issue5.xdc#L670-674). Physical UartZX run pending |

**KS2 and KS3.** [KS2 introduced a single RAM chip and shielded Wi-Fi module](https://specnext.dev/blog/2023/03/06/kickstarter-2-ramblings/).
KS3 adds an SRAM address bit and extends access in
configuration mode. [Core 3.02.03](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext.vhd#L1644-1660) retains
the normal 2 MiB map. With 256 KiB reserved for ROM, divMMC and other
functions, [NextZXOS reports](https://explorer.specnext.dev/documentation/manual/rev3/page/248) 1792 KiB for that map and 768 KiB
for 1 MiB. Check which banks are free before allocating buffers. The
[KS3 campaign](https://www.kickstarter.com/projects/spectrumnext/zx-spectrum-next-issue-3-0/faqs) also specifies additional VGA colours and +3 disk
signals on the expansion bus. A physical drive needs its matching interface.

**Fitted options.** Distinguish board-only, cased and [Accelerated](https://www.specnext.com/product/zx-spectrum-next-accelerated-computer/)
systems. Record RAM, Wi-Fi/ESP module and firmware, real-time clock and
Raspberry Pi coprocessor if present. The Pi uses UART1. The
Z80N speed selection is in the FPGA and works without a Pi.
[Next specifications and board history](https://www.specnext.com/about/)

### Core resources

| Resource | What to check |
|---|---|
| CPU and memory | Z80N with extra instructions. `#50–#57` control eight 8 KiB MMU slots. Classic paging can also change the map. Keep code, stack, tables and buffers mapped throughout a transfer. |
| Video | ULA and Timex, 8-bit 256 × 192 and 320 × 256 or 4-bit 640 × 256 Layer 2, 40 × 32 or 80 × 32 tilemap and up to [128 sprites](https://www.specnext.com/sprites/). 512-colour palette. VGA/RGB and HDMI-compatible digital output. |
| Audio and peripherals | Three AY-compatible chips and DACs, two DB9 ports, PS/2, tape and expansion bus. Check joystick and GPIO routing before accessing the ESP or Pi. |
| Transfers | DMA shares the bus. [System/Next 26.11a](https://www.specnext.com/latestdistro/) documents core 3.03.03 with a zero-wait 28 MHz mode and zxnDDMA. Record the core and active mode when measuring. Results for 3.02.04 cover that configuration alone. |

[Core registers](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/nextreg.txt) · [Layer 2 implementation](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext.vhd#L4194) · [Memory map](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext.vhd#L2916-2931)

### CPU, video and baud rates

Ports `#243B` and `#253B` select and access a NextReg. An ISR using them
must restore the selector. Keep these three settings separate.

| NextReg | Readback | Use |
|---|---|---|
| `#07` | Bits 1–0 requested, 5–4 active. Values 0, 1, 2, 3 select nominal 3.5, 7, 14 and 28 MHz | CPU budget. Check contention, wait states and DMA too. |
| `#05` | Bit 2 selects 0 for 50 Hz or 1 for 60 Hz. Pentagon forces 50 Hz. | Frame cadence and interrupt-based deadlines |
| `#11` | Bits 2–0 of the video timing | UART table index. Effective rate is `Fsys / divisor`. |

**Use the actual `#11` readback even on HDMI.** The example in
[`ports.txt`](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/ports.txt#L415-419) associates HDMI with 27 MHz. In the
[3.02.03 HDL](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext.vhd#L5208-5217) writing 7 in configuration
mode selects 0. [Timings 0 and 1 support HDMI](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/nextreg.txt#L237-249).
UartZX keeps index 7 for compatibility. Forcing divisor 234 with a
28 MHz clock would give about 119658 baud instead of the 115226 from
divisor 243.

| `#11 & 7` | Fsys (Hz) | Divisor for 115200 | Divisor for 2000000 | Effective baud for 2000000 |
|---:|---:|---:|---:|---:|
| 0 | 28000000 | 243 | 14 | 2000000 |
| 1 | 28571429 | 248 | 14 | 2040816 |
| 2 | 29464286 | 256 | 15 | 1964286 |
| 3 | 30000000 | 260 | 15 | 2000000 |
| 4 | 31000000 | 269 | 16 | 1937500 |
| 5 | 32000000 | 278 | 16 | 2000000 |
| 6 | 33000000 | 286 | 17 | 1941176 |
| 7 | 27000000 | 234 | 14 | 1928571 |

[`uart_init`](../src/next_core.inc) caches the index in RAM and sets 115200,
8N1 with flow off. With the index cached, `uart_set_baud` makes three writes
in 163 model T-states and masks interrupts for **0 T**. Initialization and
first use with zeroed state protect the read for 46 T. Initialize before
enabling interrupts. After machine reconfiguration reinitialize with traffic
stopped. [2 Mbaud divisors](../src/next_baud_2000000.inc) · [Rate changes and ESP negotiation](integration.md#next-tx-completion-and-effective-fast-rates)

### UART and flow control

- `#133B` reads status and writes TX. `#143B` reads RX and programs the divisor.
  `#153B` selects the ESP or Pi and controls the upper divisor bits.
  `#163B` sets frame and flow. Bit 7 clears the FIFOs and bit 5 enables
  flow control. NextReg `#02` bit 7 resets the ESP and the external bus.
- The [core UART](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/serial/uart.vhd) has 512-byte RX and 64-byte
  TX FIFOs. Reading status clears overflow and framing or parity flags
  (bits 2 and 6). Preserve them. At 2 Mbaud 8N1, 512 bytes fill an empty
  RX FIFO in 2.56 ms under continuous input.
- `ports.txt` mentions Issue 4 alone. Both [Issue 4](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_top_issue4.vhd#L2277-2278)
  and [Issue 5](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_top_issue5.vhd#L2461-2462) route both handshake
  directions. The [probe](../examples/next_probe.asm) accepts IDs 2 and 3.
  Verify wiring, firmware and RTS/CTS negotiation before enabling flow.
  Keep flow off when support is unknown.
- The [physical run](next-probe.md#observed-hardware-run-2026-11-17)
  recorded `0F=02`, `01=32`, `0E=04` and `11=00`, identifying KS2, core
  3.02.04 and timing 0. After a ten-frame pause, 4096/4096 bytes arrived
  with flow at 115200 and 2000000. Both controls overflowed with flow off.
  This confirms RX backpressure on that machine.

### 28 MHz wait states and 2 Mbaud RX budget

Keep theoretical wire times, zero-wait Z80 model counts, core wait-state
calculations and physical measurements separate:

- **Theoretical wire time (8N1):** `10 × Fsys / baud` equals **140 T/byte**
  nominal at 28 MHz (`#11 = 0`, divisor `14`) and 2 Mbaud (`10 × divisor` =
  140–170 T/byte across `#11 = 0..7`). Under continuous input without flow
  control, the 512-byte RX FIFO fills in 71,680 T (2.56 ms at 28 MHz).
- **28 MHz wait-state rule (verified in core 3.02.03 HDL `b047011`):**
  In [`zxnext.vhd`](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext.vhd#L3169-3181),
  [`t80n.vhd`](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/cpu/t80n.vhd#L1741)
  and [`zxnext_top_issue4.vhd`](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_top_issue4.vhd#L1104-1115),
  SRAM reads allocate the entire 28 MHz period while writes use the 5×28 MHz
  clock. Line 3175 of `zxnext.vhd` inserts **+1 wait state (+1 T)** on
  **every memory read cycle** (`cpu_rd_n = '0'`) at `cpu_speed = "11"` (28 MHz)
  targeting external SRAM or Bank 5 BRAM — covering both M1 opcode fetches
  (`+2 T` on `ED`/`CB`/`DD`/`FD` prefixed instructions) and non-M1 operand/data
  reads (note the commented-out line 3174 restricted waits to M1 or DMA).
  Memory writes, I/O cycles and reads from the first 8 KiB of Bank 7 BRAM do
  not assert `sram_wait_n`.
- **Core caveat:** Physical UartZX runs used core `3.02.04` (same 3.02.x
  architecture; RTL not separately tagged in `b047011`). Core `3.03.03` adds a
  zero-wait 28 MHz mode (not in `b047011`). Always record the core revision
  and active mode when measuring.
- **Why inline byte-by-byte work overflows without RTS/CTS:** In a loop that
  polls status, reads RX, writes RAM and computes per-byte work inline (for
  example an inline CRC table lookup or bitwise update), every instruction
  fetch, prefix, immediate and table read in SRAM or Bank 5 adds `+1 T` on
  core 3.02.03 (~20–25% overhead over zero-wait Z80 counts). A loop at
  115–125 model T/byte exceeds the 140 T/byte wire limit once wait states are
  included (bitwise CRC already exceeds it before waits), steadily filling the
  512-byte FIFO until `UART_RX_OVERFLOW` (`0x04`) latches. Decouple burst
  drains into RAM from CRC/parsing, or enable verified RTS/CTS on Issue 4/5.

| Routine (leaf) | Code | Model T/B | 28 MHz calc T/B (3.02.03) | `DI` / `0x6B` | Validation |
|---|---:|---:|---:|---|---|
| `uart_read_block_now` (`next_read_block_now.inc`) | 30 B | 64 | 78 (`64 + 14` reads) | No / No | Model only (30 B rewrite postdates 2026-12-01 HW run) |
| `uart_read_near_full` (`next_read_near_full.inc`) | 34 B | 34 | 41 (`34 + 7` reads) | No / No | Model only (physical Next HW pending) |
| `uart_dma_read_block` (`next_dma_block.inc`) | 88 B | 529–542 setup | 6 bus (`dma.vhd` 3+3) + setup | Yes / Yes | 1.0.0 body (`123 B`) verified on 3.02.04; 88 B rewrite model only |

The DMA leaf programs port `#6B` with `OTIR`, which leaves its count on the
high address byte. [`ports.txt`](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/ports.txt) decodes only the
low byte of that port (`XXXX XXXX 0110 1011`).

## divMMC

**Storage, firmware and serial I/O are separate layers.** A divMMC
provides SD/MMC access over SPI and memory paging. A divIDE uses IDE
storage. [esxDOS](https://esxdos.org/index.html) supplies commands, filesystem access and an
NMI browser on supported setups. The Next's built-in SD interface and
its internal UART have separate controls.

| Implementation | Features | What to check |
|---|---|---|
| DivMMC EnJOY! [mini](https://www.bytedelight.com/wp-content/uploads/2017/02/DivMMC-EnJOY-mini-Manual.pdf) and [PRO ONE](https://www.bytedelight.com/wp-content/uploads/2020/06/DivMMC-EnJOY-PRO-ONE-Manual.pdf) | The documented mini has 128 KiB and no joystick. PRO ONE has two SD slots, two joystick ports and a pass-through connector. | NMI, reset, host selection and potential Kempston conflicts. SD support alone establishes no UART capability. |
| [divMMC Future](https://www.tfw8b.com/divmmc-future-guide/) | SD, automatic configuration, Kempston and esxDOS menu | With the card active even a 128K boots in 48K mode. Its CPU clock stays fixed. |
| [Original DivTIESUS](https://github.com/mcleod-ideafix/divtiesus) | 8 KiB EEPROM, 128 KiB RAM, automatic host detection, pass-through and Soft +3E option | Identify the PCB and programmable logic revision |
| [DivTIESUS Maple](https://github.com/anarsoul/divtiesus_maple/blob/77932b8/README.md) | 8 KiB EEPROM, 128 or 512 KiB SRAM, optional Kempston and ZX-Uno compatible UART | Confirm that the ESP and UART are fitted and the board clock matches the CPLD design |
| Next | divMMC-compatible storage with 128 KiB dedicated in the core map | Use the Next driver for the internal ESP |

**Maple memory map.** In the [reference CPLD](https://github.com/anarsoul/divtiesus_maple/blob/77932b8/cpld/divmmc_mcleod.v)
`#E7` selects the SPI device and `#EB` transfers data. At `#E3`,
`CONMEM` (bit 7) forces EEPROM into `#0000–#1FFF` and the selected SRAM
bank into `#2000–#3FFF`. Bits 5–0 select 8 KiB pages as fitted.
`MAPRAM` (bit 6) latches and allows page 3 to act as ROM during automapping.
NMI entry or selected ROM routines can change the low memory map.
On +2A/B and +3 in all-RAM mode this implementation inhibits automatic
esxDOS shadowing. Avoid using `#E3` as a presence probe.

**Maple serial interface.** [Selector `#FC3B` and access port `#FD3B`](https://github.com/anarsoul/divtiesus_maple/blob/77932b8/cpld/config.vh)
indirectly address `#C6` (data) and `#C7` (status). The
[CPLD clock](https://github.com/anarsoul/divtiesus_maple/blob/77932b8/cpld/tld_divtiesus.v) sets the nominal 115200 baud rate.
The design's 24 MHz parameter belongs to the peripheral.

- [ZX-Uno compatible status](https://github.com/anarsoul/divtiesus_maple/blob/77932b8/cpld/zxunouart.v). Bit 7 means RX pending
  and bit 6 TX busy. Reading status preserves the data. A write while busy
  drops the byte. An ISR using the selector must restore it before returning.
- The [receiver](https://github.com/anarsoul/divtiesus_maple/blob/77932b8/cpld/uart.v) holds one byte and raises RTS until
  `#C6` is read. The ESP must honour CTS. The CPLD has no flow-control input
  for TX. Check the [ZX-Uno core](https://github.com/mcleod-ideafix/zxuno_spectrum_core/blob/6302d3b/common/zxunouart.v) or the particular implementation
  before applying this behaviour to another board.

## Before measuring

1. Record host, PCB, ROM or core, UART, ESP firmware, frame format and flow
   control. On Next capture `#00`, `#01`, `#03`, `#05`, `#07`, `#08`, `#0E`,
   `#0F` and `#11`. Record bank placement for code, stack and buffers.
2. On Classic use the model's fixed clock. **304 T** is calculated at 3.5 MHz.
   The **308–312 T** from the [divTIESUS calibration](divmmc-ab.md#why-the-304-t-model-overestimates-b)
   fit the observations. The measured 70908 T/frame, [published as 70900.9375](divmmc-ab.md#sub-frame-result-2026-12-12),
   cannot identify the oscillator frequency on its own. The 2431–2496 T intervals in the
   [stress tests](../tests/test_classic.py) inject peripheral delays. Never
   interpret them as ZX turbo modes.
3. Check one-byte and long blocks, pending RX, busy TX, timeouts and errors.
   Distinguish model T-states from board measurements and record the binary
   tested. Repeat on the target PCB before claiming a hardware result.
   [divTIESUS comparison](divmmc-ab.md) · [Next battery](next-batch.md) · [Sources and revisions](sources.md)
