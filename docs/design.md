# Canonical driver design

What each backend in `src/` takes from the application drivers listed in
`sources.md`, what it leaves out, and why. One section per backend, written
when that backend is designed.

See the [hardware reference](hardware.md) for machine revisions, clock domains,
UART wiring and the scope of the physical tests.

## Shared contract

Every compatible full backend offers the same entry points, so the helpers
in `send.inc` and the applications do not care which one is included.
`<backend>_core.inc` supplies init/read/raw read/write and required safety;
the other routines are optional leaves. The README lists emitted costs and
`integration.md` documents selection, state ownership and SpecTalkZX adoption.

| Entry | In | Out |
|---|---|---|
| `uart_init` | | Driver ready, failure latches clear |
| `uart_read` | | CF=1 and A = byte, or CF=0: none waiting, or the stream is damaged |
| `uart_read_raw` | | As `uart_read`, ignoring earlier receive errors. On the Next and the AY, the read that latches a new error reports no byte. On the AY, if only the second byte of a pair is damaged, that read still returns the first |
| `uart_ready` | | CF=1 when `uart_read` would return a byte; nothing is consumed. On the AY it only sees a second byte already held: poll with `uart_read` |
| `uart_write` | A = byte | CF=0 sent, CF=1 not sent. Preserves A, BC, DE, HL |
| `uart_flush` | | Discards pending input and clears receive errors on success. CF=1 (Next, AY): it gave up with input still arriving; reads stay refused until a flush completes or init |
| `uart_read_block` | HL = buffer, B = room | HL = next free position, D = room left, CF=1 buffer full |
| `uart_write_string` (`send.inc`) | HL = NUL-terminated text | CF=1 and HL at the unsent byte on failure |
| `uart_write_block` (`send.inc`) | HL = data, BC = length | CF=1, HL and BC at the unsent byte on failure |

`uart_read` preserves DE and HL. A failed `uart_write` latches
`uart_tx_failed` and later writes are refused until `uart_init`. An
application may alias that byte to its own nonzero failure state or transfer
the failure before clearing it, taking over fail-stop and all disconnect
effects. The default divMMC/Next destination stores 1; a nonzero state,
including application state 2, remains unchanged on later sends. divMMC's
fast selection can tail-jump directly to the application's first-failure
handler; see the tested 0/1/2 example in `integration.md`. On Next and AY an
application with its own recovery may use `uart_read_raw` and transfer
`uart_rx_errors` before clearing it. It then owns loss notification, bounded
purge and resynchronization; it need not include `uart_flush`. Errors noticed
during TX must also reach that owner. No routine
uses IX, IY or the alternate registers unless its header says so. divMMC and
Next implement this contract in full. A bit-banged port cannot: the AY
section lists its exceptions.

## Block and ring costs

Modelled Z80 T-states from entry through RET, compared with
[`c70cf97`](https://github.com/IgnacioMonge/UartZX/commit/c70cf97a5322c2f3ed8c5094419ca01b18bf4bb1).
Counts include setup and exclude interrupts, contention and Next wait states.

| Backend | Call and starting conditions | Before | After | Reduction |
|---|---|---:|---:|---:|
| ZX / Next | `uart_ring_read`, 255 contiguous bytes | 9,586 | 5,492 | 42.7% |
| ZX / Next | `uart_ring_read`, 255 bytes across wrap | 9,586 | 5,530 | 42.3% |
| ZX | `uart_ring_drain`, budget 128, empty | 321 | 220 | 31.5% |
| ZX | `uart_ring_drain`, budget 128, one held byte | 554 | 393 | 29.1% |
| ZX | `uart_read_block`, 256 bytes, 304 T between release and arrival | 91,175 | 90,681 | 0.5% |
| ZX | `uart_read_block`, 256 bytes, 308–312 T between release and arrival | 96,785 | 90,681 | 6.3% |
| Next | `uart_ring_drain`, 255 bytes queued | 57,841 | 42,461 | 26.6% |
| Next | `uart_read_block`, 256 bytes queued | 18,736 | 15,680 | 16.3% |
| Next | `uart_write_block_fast`, 64 bytes, empty TX FIFO | 4,554 | 3,826 | 16.0% |

`uart_ring_pop` loads the tail and page together. It takes 84 T to return
a byte and 44 T if the ring is empty. Both drains return in 43 T without
touching the UART if the ring is already full.

The ZX delay range comes from the [divTIESUS model sweep](divmmc-ab.md#why-the-304-t-model-overestimates-b).
For short blocks, compare the original loops, the first bulk optimisation
([`1d9c34a`](https://github.com/IgnacioMonge/UartZX/commit/1d9c34a19f8697deb65e2c48ca4400b96581de94))
and the current code. RX starts with one byte waiting. With room for two,
the second byte never arrives and the driver runs the full idle timeout.

| Backend and operation | `c70cf97` | `1d9c34a` | Current |
|---|---:|---:|---:|
| ZX RX, room for one | 140 | 164 | 134 |
| ZX RX, room for two | 982 | 1,030 | 974 |
| Next RX, room for one | 121 | 128 | 110 |
| Next RX, room for two | 5,586 | 5,605 | 5,404 |
| Next fast TX, one byte, FIFO ready | 144 | 162 | 144 |

With room for two, the last of the 32 ZX or 96 Next idle polls now falls
871 T or 5,267 T after the first data read. A byte arriving just after that
sample stays available to the next call.

For a 1,024-byte Next send with space always available, the three counts
are 71,754, 61,584 and 60,109 T. With initially empty FIFOs, no RX traffic
and a 140 T byte time, they are 134,672, 134,731 and 134,592 T. Once the
FIFO fills, line speed dominates and the polling phase affects the last wait.
For example, if a full FIFO frees a slot at T=75, the current one-byte TX
samples at T=70 and T=200 and returns at T=324. At `1d9c34a` the first
sample was at T=77, so that same call finished at T=162. The ready figures
assume space at the first sample. Individual stalls can move either way.
At 140 T per byte, 128 bytes starting with empty FIFOs take 9,294 T
compared with 9,209 T before the size reduction.

## divMMC / ZX-Uno (2026-11-14)

### Hardware model

Read from the ZX-Uno core (`mcleod-ideafix/zxuno_spectrum_core`,
`common/zxunouart.v` and `common/uart.v`) and the open divTIESUS CPLD
(`anarsoul/divtiesus_maple`, `cpld/`), whose register decode is the same file
apart from clock wiring.

- **A status read changes nothing.** The status byte is wired straight from
  `{rx_ready, tx_busy}`. Polling never consumes data.
- **The receiver holds one byte.** At the stop bit it sets RX-ready, raises
  RTS and stops sampling the line until the data register is read. So the ESP
  must honour CTS (SpecTalkZX and NetChessZX send
  `AT+UART_CUR=115200,8,1,0,2` for this): without it, back-to-back
  bytes are lost whatever the driver does; with it, nothing is lost however
  slowly the driver reads, and each data read is what lets the next byte
  start.
- **A data write while TX is busy is dropped** without any indication.
- **TX has no flow control input.** Busy lasts one byte (304 T-states at
  3.5 MHz). The write fails if every sample through the timeout reports busy.
- **The baud rate is not programmable.** It is a parameter of the ZX-Uno
  core (115200); the driver has nothing to set.

The decode still declares an unused `leyendo_estado` register, which suggests
older cores reacted to a status read; those cores are not supported.

On an unattached port, `#FF` sets both TX-busy and RX-ready. The Spectrum
48K can also expose screen data during ULA fetches. A screen byte with bit 6
clear lets a write return success. Applications detecting an ESP must bound
their receive loop and check a complete protocol reply. The README example
sends `AT` and checks for an `OK` line. [48K floating-bus measurements](https://k1.spdns.de/Develop/Projects/zxsp/Info/Floating%20bus%20technical%20guide.html)

### Feature ledger

| Feature | Found in | Decision | Reason |
|---|---|---|---|
| Lean read: status then data, 60 T empty, 103 T with a byte | NetChessZX, SpecTalkZX, BitStream | Taken | Status reads are free of side effects |
| Read preserves DE and HL | NetManZX (its timeout loop depends on it) | Taken | |
| One-byte RX cache: peek with value, stash before a TX wait | BridgeZXadv, NetManZX | Dropped | The receiver already holds the byte; the cache costs 29 T on every read |
| RX moved into a ring while TX waits | BitStream | Dropped | TX waits one byte at most and the receiver holds its byte meanwhile; the driver owns no ring |
| Ready without consuming, status only | NetChessZX, BitStream | Taken | |
| Bounded TX wait | all | Taken, 256 samples | The first and last busy samples are 10710 T apart (3.06 ms at 3.5 MHz). Longer budgets (4096 in NetManZX, 16384 in BitStream) delay a busy timeout |
| TX failure latch until re-init | SpecTalkZX, BitStream, NetManZX (`io_error`) | Taken | One gate before I/O; first timeout tail-jumps to the assembly-time destination. Default latches 1; application may own immediate effects. States 1/2 never repeat effects |
| Caller retries after a TX timeout | NetChessZX (C layer) | Dropped | On this hardware a timeout is not transient |
| Write preserves A, BC, DE, HL | NetManZX, BridgeZXadv (BC, DE) | Compatible A adapter | Optional 12 B wrapper around one L-input algorithm. Fast entry preserves E/HL for real Classic inline callers and avoids saves |
| Init without HALT, DI or EI | NetChessZX, BitStream | Taken | The driver does not depend on the interrupt setup |
| Init reads the status and data registers unconditionally ("prime") | BridgeZXadv, NetChessZX, SpecTalkZX, BitStream | Replaced by a guarded read: init falls into `uart_read` | In the HDL a status read does nothing and a data read only matters while a byte is waiting. 19 bytes less. Every application has only run on hardware with the unconditional reads |
| Report "no byte" when no UART answers | external audit | Not taken; documented in the header | Three variants were measured: reject status `#FF` (+9 bytes, +12 T-states on every read), gate on `uart_tx_failed` (+15 bytes, +22 T-states, only after a failed write), reject non-zero low status bits when RX-ready is set (+13 bytes, +16 T-states per byte). The last one would make reception depend on six status bits being zero on every CPLD image in the field, to help only a machine with no UART |
| Frame-paced drain inside init | BridgeZXadv, NetManZX, SpecTalkZX | Dropped | The application calls `uart_flush`, once per frame if it wants to wait |
| Flush of fixed length | SpecTalkZX | Taken, 512 reads | A flush that stops at the first empty poll (BridgeZXadv) ends after one byte: the next one is still a frame away |
| Fast bulk receive | BitStream (inline drain into its ring), BridgeZXadv (loop inlined in the application) | Taken as `uart_read_block` into a linear buffer | Ring-agnostic: the application passes the room up to its wrap point |
| Several status samples per idle-count step | BridgeZXadv (eight; +5 % measured on hardware) | Taken, four | Shortens the wait between a byte arriving and its read |
| String and block send | BitStream, NetChessZX (C), NetManZX | Taken, in `send.inc` for all backends | |
| Register constants for consumers that inline their own loop | BridgeZXadv | Taken | |
| C entry points (`_ay_uart_*`, `_net_uart_*`) | NetChessZX, SpecTalkZX, BitStream | Left to each application | Names and ABI differ per application |

An earlier recommendation of 4096 TX polls came from the Next at 9600 baud;
it does not apply to this hardware.

### Numbers

- 168 bytes with its state byte, 192 with `send.inc` (the copied BridgeZXadv
  driver was 195).
- Compatible core: 77 code bytes; fast core with default failure destination:
  68, or 65 when `divmmc_fast_open.inc` runs into it without a jump. The fast
  core with an application destination is 61 bytes. Classic's
  complete init/read/send specimen is 88 bytes, below the original 101.
- TX ready: fast L-input 143 T-states, zero internal stack; compatible A-input
  228 T-states, six temporary stack bytes (excluding the caller's return address).
  The compatible API formerly cost 75 bytes, 198 T-states and four stack
  bytes; sharing the L-input algorithm trades +2 code bytes/+30 T-states/+2
  stack bytes there for a Classic path with no integration overhead.
- `uart_read`: 60 T-states empty, 103 with a byte (measured by the test).
- `uart_read_block` occupies 66 bytes. The first status sample leaves
  the selector in A. An empty call takes 61 T and a one-byte buffer fills
  in 134 T, both without internal stack use. Only a larger buffer needs
  two stack bytes to keep the remaining room while D samples status.
  Seven groups of four polls and three more polls use D. The 32nd poll
  reuses the entry check after restoring the remaining room.
  A ready sample releases RTS 43 T later in the loop and 42 T later on
  the entry and final checks. At simulated frame delays of 304–312 T,
  successive reads are 355 T apart.

### What adopting it changes in each application

- **BridgeZXadv:** `uartReady` returned the byte and `ui.asm` compares it;
  `net.asm` reads `Uart._is_recv` and `_rx_byte`. Both go: a peek needs a
  private byte on the application side. Init no longer drains.
- **NetManZX:** `src/drivers/zxuno.asm` keeps its `UartImpl` names over the
  driver. A failed `uart_write` sets `Uart.io_error` and clears
  `uart_tx_failed`, because NetManZX clears `io_error` itself once it has
  drained the input and aborted the damaged line. Init keeps its 50-frame
  drain and ends with `uart_flush`; `is_recv`/`byte_buff` go. NetManZX does
  not send `AT+UART_CUR=115200,8,1,0,2`.
- **NetChessZX:** its send returns the result in L and retries; the wrapper
  maps CF and the retries go.
- **SpecTalkZX, BitStream:** the latch is `uart_tx_failed` and a failure
  returns CF instead of jumping to `_uart_tx_fail`; BitStream's TX no longer
  feeds its ring.

## Spectrum Next (2026-11-14)

### Hardware model

Read from the Next core (`cores/zxnext/src/serial/uart.vhd`, `ports.txt`,
`nextreg.txt`).

- **FIFOs.** RX holds 512 bytes, TX 64. A write to a full TX FIFO is dropped.
  A data read from an empty RX FIFO returns 0.
- **Status bit 2 (overflow) and bit 6 (framing or parity)** are sticky and
  cleared at the end of any status read. Whoever reads status must keep what
  it saw; a reader that does not loses the error for everybody.
- **Status bit 5** is a tag stored with each byte ("received while an error
  was pending") and shown for the byte at the head of the FIFO. A status read
  never clears it.
- **Status bit 7 (break)** is the live state of the line, not an event.
- **Frame register bit 7** empties both FIFOs and clears the sticky bits.
  Bit 5 enables flow control. Check [board wiring and ESP support](hardware.md#uart-and-flow-control)
  on Issue 4 and Issue 5 before enabling it.
- **Select register:** bit 6 picks the UART, bit 4 latches divisor bits
  16..14. Bit 5 is ignored by the core (every application writes `#30`).
- **Divisor** = system clock / baud. The clock depends on the video timing in
  NextReg `#11`. [Indices 0–6](hardware.md#cpu-video-and-baud-rates) span 28 to 33 MHz.
  Index 7 retains the 27 MHz setting. HDMI can use indices 0 and 1.
- **Reset.** NextReg `#02` bit 7 holds the ESP and the expansion bus in
  reset, so `uart_esp_reset` also resets any device on the bus.

### Feature ledger

| Feature | Found in | Decision | Reason |
|---|---|---|---|
| Inline status test plus a latch routine | BridgeZXadv (`READ_STATUS`) | Taken | Every status read destroys bits 2 and 6 |
| Error mask `#44` (overflow, framing) | BridgeZXadv | Taken | Exactly the bits a status read destroys; the only mask with a hardware gate |
| Bit 5 in the mask (`#64`) | NetManZX, NetChessZX, SpecTalkZX | Dropped | With every status read latching bits 2 and 6, the tag detects nothing new, and it stays set until the byte is read: a read that refuses on it would never move on. No hardware evidence either way |
| Bit 7, break, in the mask (`#E4`) | SpecTalkZX | Dropped | A level, not an event; the start of a break already raises a framing error. How the line reads with the ESP in reset is unknown |
| Errors latch and reads refuse until an explicit discard | BridgeZXadv, NetChessZX (C layer), NetManZX (`io_error`) | Taken | A stream with a hole is never delivered as whole |
| Recover inside the driver: mark a gap in the ring, drain the FIFO | SpecTalkZX | Taken as `uart_flush`; the gap marker stays in the application | The driver owns no ring. SpecTalkZX objected to a latch that only cleared itself when the FIFO ran empty; here the application clears it when it chooses |
| Ignore receive errors | BitStream | Available as `uart_read_raw` | |
| `uart_read_raw` returns the byte on the read that latches an error | external audit | Not taken; documented in the header | Measured: +13 bytes. Only BitStream reads raw, and it loses one poll per error |
| Lean callable read | NetChessZX (80 T-states, no gate) | Taken: 40 T raw, 62 T gated when empty | BridgeZXadv 117, SpecTalkZX 99 |
| One-byte RX cache, peek with value | BridgeZXadv | Dropped | The FIFO keeps the byte; `uart_ready` is status only |
| TX refuses while RX errors are latched | BridgeZXadv, NetChessZX (C layer) | Dropped | RX health does not decide whether a byte can be queued; the application can test `uart_rx_errors` |
| Bounded TX wait with a failure latch | SpecTalkZX, BitStream | Taken, 4096 samples | Over ten byte times at 9600 baud and 28 MHz (the NetManZX sizing). 256 samples (BridgeZXadv, NetChessZX) are under one byte there |
| RX moved into a ring during a TX wait | SpecTalkZX, BitStream | Application-owned | Driver remains ring-independent. A healthy TX wait is at most one byte time, but the full failure timeout is longer. Block sends leave RX unattended. At 2 Mbaud and 28 MHz in the model, after 574 fast TX bytes the first RX data read beats overflow by only 3 T. At 575 bytes RX has already overflowed by RET. Even 128 bytes overflow with 480 already pending. Count time through the next data read. `integration.md` specifies occupancy/time budgets, tested RX service before sends, and application polling with RX service for stalled TX |
| Baud tables: 115200, 230400, 2000000 | BridgeZXadv | Taken | 115200 in the driver; every other rate is a 16-byte file an application includes only if it uses it |
| Baud tables: 9600, 57600, 1152000 | NetManZX | Taken | Same |
| Baud table: 576000 | None of the application drivers | Added | Same file layout; nearest divisors, covered by the same test |
| 2000000 baud table | BridgeZXadv and NetManZX disagree | The BridgeZXadv values | Nearest divisors; a test checks every table against the documented clocks |
| 230400 derived by halving 115200 | NetChessZX | Dropped | Same values as the table |
| Divisor stored as ready-made port bytes | SpecTalkZX | Dropped | Only pays off with a single rate |
| Three-bit timing index | NetManZX, SpecTalkZX, BitStream | Taken | The cache tag replaces the five reserved bits and keeps the low three. |
| DI/EI around the NextReg select and read | BridgeZXadv, NetChessZX, NetManZX | Taken with IFF preservation | Two interrupts can restore the selector after a wrong read. `uart_init` protects one select/read pair and saves the timing. Subsequent `uart_set_baud` calls leave NextRegs and interrupt state untouched. |
| Drain inside init | BridgeZXadv, SpecTalkZX | Dropped | The frame reset empties the FIFOs |
| Flush | BridgeZXadv (to first empty poll), SpecTalkZX (512 reads; or to empty, 1024 at most) | Taken as a quiet-window flush | At 28 MHz the FIFO looks empty after every byte; a count can end with bytes left when the FIFO was full |
| Flush that gives up says so | none | Added | The first sample beyond `UART_FLUSH_MAX` with a byte or a new RX error returns CF=1. The driver retains the observed error bits, sets `UART_RX_OVERFLOW` and keeps reads gated until recovery |
| Fast bulk receive | BitStream (drain into its ring), BridgeZXadv (loop inlined in the application) | Taken as `uart_read_block` | Ring-agnostic; new code |
| ESP reset pulse, 25 frames | BridgeZXadv, NetChessZX, NetManZX | Taken | The boot wait and whatever follows stay with the caller |
| `IM 1` before the reset wait | NetChessZX | Left to the application | Specific to its C runtime |
| Baud scan and recovery after a reset | NetManZX | Left to the application | Needs the AT layer; the driver gives the tables, `uart_set_baud` and `uart_flush` |
| 28 MHz turbo | BridgeZXadv, BitStream | Left to the application | Not a UART matter |
| 50/60 Hz detection | NetChessZX | Left to the application | Timeout pacing, not a UART matter |
| Read timeouts counted in frames | NetManZX | Left to the application | Depends on the ROM frame counter and the keyboard |
| Hardware flow controls | NextSync configuration pattern | Optional `next_flow.inc` | 32 B, no state: change only ESP frame bit 5, restore UART selection and preserve IFF. Board/pin capability, ESP negotiation, deadlines and fallback stay in the caller; init keeps flow off |
| Block send with the status test inline | none | Added as `uart_write_block_fast`, optional file `next_write_block.inc` | 117 T per pair with room in the FIFO. The generic `send.inc` path takes 183 T per byte, above the 140 T budget at 28 MHz and 2000000 baud. Both exclude Next wait states. Tests compare output, latched errors and the unsent suffix with the generic sender. |

### Numbers

T-states are plain Z80 counts measured by the tests, without the wait states
a Next adds at 28 MHz.

| | Canonical | BridgeZXadv | NetChessZX | SpecTalkZX |
|---|---|---|---|---|
| Read, nothing pending | 62 (40 raw) | 117 | 80 | 99 |
| Read, byte returned | 96 (74 raw) | not counted | not counted | not counted |
| Size | 353 bytes | 360 bytes | 239 bytes | 267 bytes |

- The 353 bytes include the 115200 table, interrupt-state-preserving reset
  controls and three state bytes. The duplex core alone is 195 bytes including
  state. The pre-modularity total was 331 bytes.
  Each further rate adds 16. The 360 of BridgeZXadv include three tables.
- Nearest divisors still miss the rate. The worst case of each table:

  | Rate | Worst error | Video timing |
  |---|---|---|
  | 9600 | −0.02 % | Index 7, 27 MHz |
  | 19200 | −0.03 % | 30 MHz |
  | 38400 | +0.04 % | 33 MHz |
  | 57600 | −0.09 % | 29.46 MHz |
  | 115200 | +0.16 % | 30 MHz |
  | 230400 | −0.39 % | 28 MHz |
  | 460800 | −0.69 % | Index 7, 27 MHz |
  | 576000 | −0.79 % | 28, 28.57 and 32 MHz |
  | 921600 | −1.36 % | 30 MHz |
  | 1152000 | +1.90 % | Index 7, 27 MHz |
  | 2000000 | −3.57 % | Index 7, 27 MHz: divisor 14, 1,928,571 baud |

  The tests calculate the rate error for each entry. Whether a particular
  ESP tolerates the 3.57 % error at index 7 requires a physical test.
- `uart_write` takes 128 T-states when the FIFO has room.
- `uart_read_block` occupies 57 bytes. A one-byte buffer fills in 110 T.
  With two or more bytes queued and enough data to fill the buffer, the
  call costs `61 × bytes + 64` T. Only a gap needs the 96-sample idle
  counter. At 2000000 baud and 28 MHz a byte arrives every 140 T-states.
- `next_read_block_now.inc` adds 30 bytes and drains queued data in 64 T/byte.
  It returns on the first empty sample.
- `next_write_block.inc` adds 80 bytes. The first byte can finish the
  call in 144 T. The loop handles two bytes in 117 T, with a fresh
  status check before each write. It finishes the low byte of the length
  first (zero means 256), then any full 256-byte spans. With space in the
  FIFO and no errors, 64 bytes take 3,826 T. A full FIFO uses `uart_write`
  and a timeout returns the exact unsent length in BC. An empty send
  touches no ports. It takes 47 T with a clear TX latch or 48 T with a
  prior failure, up from 19 T. The length check also computes the number
  of full spans, so the first byte can use the same loop as the rest.
- `uart_init` saves the video timing in one byte. Values `0xF8..0xFF`
  represent modes 0..7, so zeroed RAM is distinct from mode 0. After init,
  `uart_set_baud` takes 163 T with a table base. `uart_set_divisor` takes
  110 T with a pointer to one entry. Both execute three OUTs, leave
  interrupts untouched and use no internal stack space.
- `uart_init` takes 360 T with interrupts disabled on entry or 364 T with
  interrupts enabled. The first `uart_set_baud` before init with zeroed
  state takes 285 or 289 T respectively. Only these reads protect the
  selector for 46 T from DI through IN. A short IRQ pulse can be missed
  during that interval. Initialize before enabling interrupts to avoid it.
  Counts include RET and exclude hardware waits and interrupt handlers.

### What adopting it changes in each application

- **BridgeZXadv:** `_rx_errors` becomes `uart_rx_errors`; `READ_STATUS`
  becomes a macro on its side built from the documented sequence;
  `uartReady` no longer returns the byte; `write` no longer refuses on RX
  errors; `setBaudNNN` becomes `uart_set_baud` with a table, followed by
  `uart_flush`; turbo moves to the application.
- **NetManZX:** `src/drivers/next.asm` keeps its `UartImpl` names over the
  driver. It reads through `uart_read_raw`, reads the status before each
  byte it sends, and moves `uart_rx_errors` and `uart_tx_failed` into
  `Uart.io_error`, which only its input drain clears. Baud scan and
  recovery call `uart_set_baud` with the table files; its hard reset is
  `uart_esp_reset`.
- **NetChessZX:** `_net_uart_rx_error` maps to `uart_rx_errors` (mask `#44`
  instead of `#64`); its reset wrapper keeps `IM 1` and the boot wait; the
  50/60 Hz tick count moves out of the driver.
- **SpecTalkZX:** when a read reports nothing and `uart_rx_errors` is set, it
  marks the gap in its ring and calls `uart_flush`; TX no longer feeds the
  ring.
- **BitStream:** receive errors now stop `uart_read`; it either handles
  `uart_rx_errors` or keeps its behaviour with `uart_read_raw`.

## AY bit-bang (2026-11-14)

### Hardware model

There is no HDL to read. The model (`tests/ay_model.py`) is built from what
the three drivers agree on and from the AY-3-8912 register set.

- **Wiring.** Port A, register 14: bit 3 is TX to the ESP, bit 2 is CTS to
  the ESP (low lets it send), bit 7 is RX. Register 7 bit 6 makes port A an
  output; an input bit reads the pin only while its latch is 1.
- **Ports.** `#FFFD` selects a register and reads it back, `#BFFD` writes it.
  The model decodes A15, A14 and A1 as a 128K does and records every address
  the driver uses.
- **Clock.** A bit at 9600 baud lasts 364.6 T-states at 3.5 MHz and 369.5 at
  the 3.5469 MHz of a 128K. Every timing test runs with both.
- **ESP.** 9600 baud with CTS flow control (`AT+UART_DEF=9600,8,1,0,2`). With
  CTS high it sends nothing; the model can also ignore CTS, which is how a
  second byte shows up.
- **Upstream.** NetManZX's driver comes from netman-zx by Alex Nihirash
  (`drivers/ay.asm`, commit `9cd6173`). It was read to settle what the
  applications changed; it is not redistributed here because that
  repository publishes no licence. Its receive polling loops are in
  `src/ay_core.inc` almost unchanged, and the bit loops there reproduce its
  timing; the README licence section records what that means.

### Exceptions to the shared contract

- **`uart_ready`** only knows about a byte the driver already holds. CTS is
  high outside a read, so nothing is on the line to sample. CF=0 does not
  mean the ESP has nothing: an application polls with `uart_read`.
- **`uart_read`** waits up to 3.9 ms for a start bit with interrupts off, and
  uses the alternate registers. It preserves DE and HL like the others.
- **Interrupts** are enabled on return from every routine that touches the
  port. A frame interrupt that falls inside one is lost.
- **`uart_write`** always returns CF=0 and there is no `uart_tx_failed`: the
  port has no status. `uart_rx_errors` holds `UART_RX_FRAMING` (`0x40`) for
  a stop bit read low and `UART_RX_RECOVERY` (`0x80`) after an incomplete
  flush. A raw read with a framing error sets bit 6 and preserves bit 7.
  Either bit gates ordinary reads until a completed flush or init.
- **`uart_read_block` and `uart_flush`** end with a 3.9 ms timeout instead of
  returning at once.
- **Placement.** The code and the stack must be in uncontended memory:
  `#8000`..`#BFFF`, or `#C000` and above with an uncontended RAM page there.
  On a 128K or +2 a contended page (1, 3, 5, 7) at `#C000` also delays every
  access to the register port `#FFFD`, wherever the code is.

### Feature ledger

| Feature | Found in | Decision | Reason |
|---|---|---|---|
| TX bit loop, 370 T-states, two stop bits | upstream, NetManZX, BitStream | Timing taken unchanged; code rewritten 2026-11-22 | 9586 baud on a 128K (0.1 % slow), 9459 at 3.5 MHz (1.5 % slow). The loop is 21 bytes instead of 38 and needs no stack: both levels take one path, so every bit is 370 T-states as before, and the period follows `UART_BIT_DELAY` by the same formula |
| `uart_write` preserves A | BitStream | Taken | Shared contract |
| `uart_write` returns CF=0 | none | Added | `send.inc` stops on CF=1 |
| RX sampling loops | upstream, NetManZX, BitStream | Timing taken unchanged up to the eighth data bit; bit loops rewritten 2026-11-22 | The wait after it is longer, for the stop-bit sample (see below). The start, late and second-byte polls are the upstream code. The two bit loops shift the line into a register instead of branching on it; every port access keeps its T-state, including the 5 T-states more that the second byte has always taken after a zero bit. Old and new code were compared access by access under arbitrary line waveforms, for `UART_BIT_DELAY` 11, 25 and 54, with `tools/compare_ports.py`; `tests/test_ay.py` keeps the accesses of one two-byte read |
| 33 T-state delay inside start-bit detection | NetManZX | Dropped | It took the place of a debug border pulse (NetManZX `34c1324`); upstream and BitStream have no delay there. NetManZX has only run on hardware with it, so dropping it rests on the model: the driver accepts bit periods of 354.1 to 382.6 T without it and 358.1 to 386.6 with it; the real ones are 364.6 and 369.5, so without it the smaller margin grows from 1.8 % to 2.9 % (3.5 MHz) and from 3.1 % to 3.5 % (128K) |
| Second byte captured after CTS is raised | upstream, NetManZX, BitStream | Taken | The ESP may already have started it |
| A false start of the second byte goes back to waiting without counting | upstream, NetManZX, BitStream | Fixed: it uses up a poll | A line that keeps pulsing held `uart_read` for ever with interrupts off. No bytes, and no change for a real byte. Found by two external audits |
| CTS raised again on a timeout | NetManZX | Taken, followed by `UART_LATE_POLLS` samples (1.5 bit times) | BitStream leaves CTS low, so the ESP sends into nothing; upstream raises it and then still waits for a second byte. NetManZX, and this driver before the fix, return at once, so a byte the ESP starts just before it sees CTS rise is lost, or read from its middle by the next call: 8 of 1988 reply timings in the model, measured on that earlier version. A byte caught by the late samples accepts bit periods of 352.5 to 386.7 T since the stop-bit check (352.5 to 391.4 T before it, same method). `UART_START_POLLS` drops from 250 to 240 to keep the timeout at 3.9 ms. Found by an independent review |
| Main register set restored on every exit | NetManZX | Taken | BitStream returns from two exits with the alternate set selected |
| `uart_read` preserves DE and HL | none | Added | Shared contract. The pushes and pops are outside the timed code |
| Port value read back and modified | upstream, NetManZX, BitStream | Replaced by two constants | In init, upstream and BitStream read the latch through the data port and NetManZX through the register port, and all three write back what they read, TX low included. `#FE` and `#FA` are the values the read-modify-write produced after any write |
| CTS level between reads | low after init (upstream, NetManZX), high (BitStream) | High | The ESP keeps its data until somebody reads |
| Init waits 255 frames (upstream, NetManZX) or 50 (BitStream) | | Dropped | Waiting for the ESP to boot is the application's; stale input goes with `uart_flush` |
| Speed command sent by init | upstream, NetManZX, BitStream | Moved to `ay_speed.inc`, never called by the driver | It rewrites the ESP's flash and changes its rate for every other interface |
| Speed command at 30 T-states per bit | upstream (unrolled, 1680 bytes of code) | Taken, in 87 bytes with its text | The 115200 baud of a factory ESP. `OUTI`, `DEC E` and `JP NZ` send every bit in the same 30 T-states. `OUTI` lowers B, so the ten writes of a character go from `#BEFD` down to `#B5FD`; the AY [decodes them all as its data port](hardware.md#classic-zx). The ten port values of a character are built on the stack from the command text during the previous stop bit, which may be any length; 1.0.0 stored them in a 280-byte table |
| Speed command in a slower counted loop | NetManZX (56 T-states per bit), BitStream (65) | Dropped | 62,500 and 53,846 baud at 3.5 MHz: no ESP rate. See below |
| Bit delay in a variable | NetManZX (initialised data), BitStream (set by init) | Constant `UART_BIT_DELAY` | No application changes it; the state becomes zero-initialised |
| Ready by sampling the line | BitStream | Dropped | With CTS high the line is idle; a start bit caught by a sample is already too late to read |
| Block send with interrupts off throughout, IX as constant | BitStream | Dropped | Saves about 4 % per byte; `send.inc` does the job |
| Drain into the application ring | BitStream | Left to the application | `uart_read_block` is ring-agnostic |
| Mixer register written as `#FC` | upstream, NetManZX, BitStream | Taken in `uart_init` | It rewrites the whole register, tones A and B included. Kept because every application does it. `uart_init_keep_mixer` reads the register back and sets bit 6 only, for programs that play music |
| Stop bit checked | none | Added | Upstream and both applications store a byte after its eighth data bit, so a line held low read as a run of `#00` bytes. The stop bit is sampled 9.4 to 9.7 bit times after the start edge, as measured in the model, for the first byte and for a second one. A low one drops the byte and latches `UART_RX_FRAMING` in `uart_rx_errors`; reads stay refused until `uart_flush`, as on the Next. A read that gets a byte takes 128 T-states more, one that times out 22 more, for the gate. With `uart_init_keep_mixer` and the gate in `uart_ready` the driver grew by 80 bytes. External audit |
| Interrupt state preserved | none | Not taken | Every source returns with interrupts enabled |

### The speed command never reached a factory ESP

Upstream sends `AT+UART_DEF=9600,8,1,0,2` with one unrolled `OUTI` per bit:
30 T-states, 116,667 baud at 3.5 MHz, which an ESP at 115200 can read.
NetManZX (since its first commit) and BitStream replaced the unrolled code by
a counted loop of 56 and 65 T-states per bit. Neither rate is one an ESP
listens at, so in both applications the command is noise: they work only
with an ESP that already runs at 9600 baud.

`uart_esp_set_9600` restores the upstream timing. This is a behaviour change
with a persistent effect, which is why the driver never calls it: an
application that does will leave the ESP at 9600 baud for divMMC and Next
software too. At 30 T-states the rate is 1.3 % fast at 3.5 MHz and 2.6 % fast
on a 128K.

### Numbers

T-states measured by the tests on the Python `z80` emulator.

| | Canonical | Copied NetManZX driver |
|---|---|---|
| Size (including state) | 436 bytes, plus 87 for `ay_speed.inc` | 656 bytes |
| TX bit | 370 | 370 |
| `uart_write` | 4227 | not measured |
| `uart_read`, byte | 5483 | not measured |
| `uart_read`, timeout | 13738 (3.9 ms) | not measured |
| Bit period accepted | 353.9 to 383.6 | 358.1 to 386.6 |
| Speed command bit | 30 | 56 |

- `tests/test_ay.py` reads at both clocks with the ESP 2.5 % fast and 2.5 %
  slow, for nine positions of the start edge.
- The accepted bit period is now the range that three cases all pass: one
  byte at nine positions of the start edge (353.9 to 387.4 T), a byte pair
  at seven phases (353.5 to 383.6 T) and a byte caught by the late samples
  (352.5 to 386.7 T). Before the stop-bit check the same method gave 354.1
  to 383.3 T. The NetManZX figure comes from the earlier method.
- The whole speed command takes 22,452 T-states (6.4 ms at 3.5 MHz) with
  interrupts off and 12 bytes of stack. With the stored port values of 1.0.0
  it took 8802: the difference is stop-bit time spent building the next
  character.

### What adopting it changes in each application

- **NetManZX:** `src/drivers/ay.asm` keeps its `UartImpl` names over the
  driver. Its init calls `uart_init` and keeps the 255-frame wait for the
  ESP; it sends no speed command, so the ESP must already run at 9600 baud
  with CTS flow control, as it had to before. `_baud` and the second-byte
  variables are gone; `uartRead` keeps DE and HL. After a byte with a bad
  stop bit `uart_read` reports nothing until `uart_flush`: its read loop
  must call `uart_flush` when `uart_rx_errors` is set, as on the Next.
- **BitStream:** `ay_uart_ready` and `ay_uart_ready_fast` no longer sample
  the line: its drain polls with `uart_read` or uses `uart_read_block`.
  `ay_uart_send_block` becomes `uart_write_block`. The 50-frame wait and the
  speed command leave init. Its C wrappers stay on its side. Its drain
  must call `uart_flush` when `uart_rx_errors` is set, or reads stay
  refused after a byte with a bad stop bit; `uart_read_raw` skips that.
