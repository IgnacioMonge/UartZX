# Integration and SpecTalkZX adoption

UartZX owns register access, bounded TX, fail-stop and RX error capture.
The application owns scheduling, buffers, framing, recovery and disconnect
effects. Selecting smaller includes does not change that boundary.

Check the [host, board, clock and UART](hardware.md) before choosing a backend.
For repository setup and explicit upstream update checks, use the
[pinned dependency guide](dependency-integration.md). The application owns
adoption and validation of each new UartZX revision.

## Measured scope — 2026-11-17

This section is the record of that day's measurements and is kept as it was.
A size pass on 2026-11-22 changed the bytes of every selection below without
changing entry points, contracts or port accesses: the Classic specimen at that revision was
89 B and 147 T-states, the compatible divMMC core 78 B and 232 T-states. The
current figures are in the [README](../README.md#optional-costs) and in the
sections that follow this one.

These UartZX measurements started from `014d21d` and used the following
consumer snapshots read-only:

- Original Classic: `C:/dev/SpecTalkZX dev`, reference `2140e6b`.
- Previous integration snapshot: `C:/Users/ignac/.codex/worktrees/uartzx-evaluation/SpecTalkZX dev`,
  branch `codex/uartzx-classic`, including its uncommitted work.
- Real callers: `src/clock_classic.c`, `asm/spectalk_asm/40_text_numeric_screen.asm`,
  `src/net_classic.c`, `src/spectalk.c`, and the integration's compiler listings
  in `build/evidence/main_build.c.lis` and `spectalk_asm.asm.lis`.

The inline SNTP sequence stores the second decimal digit in E across the
first send. The string and compiled C callers also keep pointers in HL.
The fast contract therefore preserves **E and HL**; a C ABI alone would miss
these requirements. BC and D are scratch in the original Classic writer.

Both original and integrated UART modules were freshly assembled in temporary
files, with their original instructions unchanged and only object directives
adapted to the common syntax. Both assemblers emitted identical bytes. The
measurements below execute those bytes against the UART model: status is read,
the requested byte (`0x5A`) is transmitted, and pending RX is not consumed.
These before values are reproduced measurements, not timings copied from notes.

| Selection | UART code | Persistent UART state | Internal TX stack | TX ready |
|---|---:|---:|---:|---:|
| Original complete Classic module, `2140e6b` | 101 B | 1 B shared | 0 B | 150 T |
| Prior complete Classic integration, `014d21d` core | 116 B | 1 B shared | 6 B | 256 T |
| New complete Classic, fast L entry | **90 B** | **same 1 B shared** | **0 B** | **150 T** |
| New Classic + optional compatible A adapter | 102 B | same 1 B shared | L: 0 B; A: 6 B | L: 150 T; A: 235 T |
| Previous generic compatible divMMC core | 75 B | 1 B | 4 B | 198 T |
| New generic compatible divMMC core | 82 B | 1 B | 6 B | 235 T |
| New generic compatible full divMMC include | 163 B | 1 B | 6 B | 235 T |
| New fast divMMC core + default failure destination | 70 B | 1 B | 0 B | 150 T |
| New fast divMMC core + external failure destination | 63 B | 1 B shared | 0 B | 150 T |

Classic's **90 B = 63 B init/read/fast-send core + 27 B initialization wrapper**.
The L entry is an EQU alias and emits zero adapter bytes. Count all of these
bytes even if some labels are unreferenced. The only excluded dependencies
are those already external to the original module: **`_frame_wait`,
`_uart_tx_fail`, and the shared byte `_uart_tx_failed`**. State is shown
separately in the table; it is reused, never allocated a second time.
Test callers, test instrumentation and external handler implementations are
not UART module code. The optional A adapter is deliberately absent from the
minimal Classic selection; linking it costs 12 B and is shown separately.

Cycles run from the entry of `_ay_uart_send` to its return, excluding the
caller's CALL, with TX ready on the first status sample. The A rows measure
`uart_write` by the same rule. Stack excludes the caller's two-byte return
address; it records the deepest internal use, also observed at port I/O.
The fast path makes no stack writes. The former 192-sample Classic timeout
becomes 256 samples; it remains bounded. All rows use plain Z80 timing without
contention, interrupts occurring inside TX, physical UART latency or Next waits.

`tests/test_classic.py` compares sjasmplus and z88dk-z80asm bytes, then links
separate caller, UART and external-effects objects with code at `0x8100`,
effects at `0x9000` and BSS at `0xC000`. The minimal UART section is exactly
90 B plus the 10 B test caller; the compatible selection is 102 B plus that
caller. Generic compatible selections and every other backend also have
separate-object link checks in `tests/test_modularity.py`. No selected code
is assumed to disappear through dead-code elimination.

Reference SHA-256 (files read without modification):

- Original module: `07aa20307cf4c319c116ddcd38dbf808ab35852076626be6237be53d005510e0`.
- Integration adapter: `1fc8230ce892749462506de7f24bf373aa2ca316278d31f10a895048f905a1cc`.
- Integration vendored core: `9eb8b1a1b48dbbae8e19c96230c31a91e905471cc011f46b50478e5a708651b5`.

Tools: sjasmplus 1.23.1, z88dk-z80asm 24860-762578732c-20260630,
Python 3.11 and the `z80` emulator. GitHub tags and releases were checked:
none published, so the changelog tracks the first release under Unreleased.

Verification from the UartZX root:

```powershell
& 'C:/Program Files/Python311/python.exe' -m unittest discover -s tests -v
```

Result: **69 tests pass**, covering all three backends, compatible examples,
selected sizes/links and the Classic regressions. `git diff --check` passes.
During those library measurements, both consumer Git statuses and the
three reference hashes above remained unchanged.

**HW PENDING.** The tests model UART ports and frame waits. They do not
validate real CTS/ESP timing, contention, interrupt/NMI stack high-water or
the guarded initial read on physical hardware. The initial library
measurements did not rebuild, migrate, deliver or push a full consumer; final
resident/overlay guards must be checked when a consumer adopts the change. The earlier Next
specimen remains 233 B versus its original 267 B module, but is not a complete
replacement: RX service, gap marking and recovery still need integration.

## Includes, ABI and placement

The compatible `<backend>_core.inc`, `<backend>.inc` and `send.inc` retain their
public entries and register contracts. divMMC has one transmission algorithm,
kept in two files that a test holds byte for byte alike, as it does the
shared part of `divmmc_core_try.inc`: `divmmc_fast.inc`
ends in the jump to the failure destination, `divmmc_fast_open.inc` runs
into whatever follows it. Neither includes another file, so the fast
selection still builds without an include path. The compatible core
composes the open one with the default destination and the optional
preserving A adapter. The leaves have no runtime
options, indirect calls or preprocessor feature combinations; the optional
`*_auto.inc` files, for `sjasmplus` only, select among them with `IFUSED`
([below](#importing-only-what-is-called)).

| divMMC file | Supplies | Code |
|---|---|---:|
| `divmmc_fast_open.inc` | `uart_init`, `uart_read`, `uart_read_raw`, `uart_write_fast` (L); a TX timeout runs into the next include | 58 B |
| `divmmc_fast.inc` | The same, closed with `jp uart_tx_fail` | 61 B |
| `divmmc_core_try.inc` | `uart_init`, `uart_read`, `uart_read_raw`: the same code without `uart_write_fast`, for programs that send only with `uart_try_write_fast` | 34 B |
| `divmmc_tx_fail.inc` | Default `uart_tx_fail`: latch 1, CF=1 | 7 B |
| `divmmc_write.inc` | `uart_write` (A), preserves A/BC/DE/HL | 12 B |
| `divmmc_try_write_fast.inc` | `uart_try_write_fast` (L), one TX attempt, reports pending RX when busy | 25 B |
| `divmmc_core.inc` | Open core, default destination and A adapter, same existing API | 77 B |
| `divmmc.inc` | Compatible core + ready/flush/read-block | 167 B |

Choose `divmmc_fast.inc` plus **one** failure destination: either define
`uart_tx_fail EQU application_handler`, or include `divmmc_tx_fail.inc`.
For the default destination, `divmmc_fast_open.inc` with `divmmc_tx_fail.inc`
as the very next include saves the 3-byte jump (65 B in all). Nothing else
may come between the two: after 256 busy samples the open core executes
whatever follows it.
If `uart_try_write_fast` is the only single-byte transmitter, select
`divmmc_core_try.inc` instead: 59 B with `divmmc_try_write_fast.inc`. It needs
no failure destination, because it has no blocking writer that times out.
Include `divmmc_write.inc` only if an A-input caller or the generic string/block
helpers needs it. The L input is native, so an L caller needs no adapter.
The fast selection alone intentionally has no `uart_write` label. Both
`divmmc_core.inc` and `divmmc.inc` include that label and its compatible
contract automatically. The +2 B/+30 T/+2 B stack tradeoff on compatible
A-input writes, against the earlier 75 B core, buys a single shared algorithm
with a zero-overhead Classic L entry. Read costs remain 60/103 T-states empty/byte.
The optional `uart_read_block` fills a one-byte buffer in 134 T with no
internal stack use. It needs two stack bytes only while polling for more
data. See the [block timing measurements](design.md#block-and-ring-costs).

For z88dk, pass `-I<UartZX>/src` for nested includes, including the compatible
divMMC core. Use consumer-owned SECTION/PUBLIC/EXTERN declarations; shared
source leaves contain none. Keep one symbol scope per driver and keep code
and state resident and mapped while called. State must be writable RAM and
initialized on cold start or through `uart_init`; AY cache bytes stay adjacent.
Both AY initializers leave R14 selected for direct port A access.

No core uses IX or IY. divMMC and Next preserve IFF; AY timed I/O returns with
interrupts enabled and still needs uncontended code/stack. Drivers are not
reentrant: an interrupt handler must not operate the same UART/AY registers
or change required banks. On ZX-Uno, an ISR using another peripheral through
`0xFC3B` must restore the interrupted register selection before returning.
The UART may resume a poll or data access at `0xFD3B` immediately.
Next `uart_init` selects ESP, resets the FIFOs, selects 8N1, refreshes the
video timing from NextReg `0x11` and programs 115200. Subsequent
`uart_set_baud` calls use that timing without touching NextRegs or masking
interrupts. Both baud setters reselect ESP and clear divisor bits 16..14
before writing the lower 14 bits through `0x143B`. Keep ESP selected across
both writes.

### Importing only what is called

Three ways give a program the core plus the optional leaves it uses and
nothing else. They emit the same driver bytes; the toolchain decides which
one applies.

| Toolchain | How | Who selects |
|---|---|---|
| Any | Include the leaves by hand, from the tables of the README | The programmer |
| `sjasmplus` | `include "<backend>_auto.inc"` plus the state files | `IFUSED`: a leaf is assembled only when one of its entry points is referenced anywhere in the source or, inside a `MODULE`, in that module |
| `z88dk`, C or assembly | Build `bindings/z88dk/uartzx_<backend>.lst` into a library and link it with `-l` | The linker: one module per leaf and per C function |

The automatic includes hold no code and no options of their own. Each is
the list of the leaves of one backend, a dependent before what it calls, so
a single pass sees every reference; keep that order when adding a leaf.
`tests/test_auto.py` compares 17 selections with the same leaves included by
hand, byte for byte. State is never selected: include `<backend>_vars.inc`,
and `ring256_vars.inc` when the ring is used.

The library modules add what the shared leaves leave out on purpose:
`SECTION code_user` or `bss_user`, and the `GLOBAL` declarations of
`bindings/z88dk/lib/uartzx_syms.inc`. A constant is exported by the module
that defines it and resolved at link time. An assembly program that calls
`uart_init`, `uart_read` and `uart_write` links the core and its state, and
no more (`tests/test_z88dk_lib.py`).

The 113-byte `ring256.inc` includes six leaves (`_init`, `_used`, `_free`,
`_push`, `_pop` and `_drain`). Add `ring256_read.inc` for batch copies.
For Next IM2 the common ring leaves are `_init` with either `_pop` (28 B
total) or `_read` (53 B total). Both drains compute free space directly.
Reserve an aligned RAM page and the three bytes in `ring256_vars.inc`.
`uart_ring_read` copies up to B bytes into HL, returns the count in A and
advances HL. B=0 copies nothing here. For `uart_read_block_now` it means 256.
The reader snapshots the count, copies one or two spans with `LDIR` (21 T
per byte plus setup), then publishes the tail. An interrupt producer can
append bytes during a copy but cannot reuse any of its slots until it ends.

## Classic fast contract and failure ownership

`uart_write_fast` takes L. It destroys AF/BC/D, preserves E/HL/IX/IY, alternate
registers and IFF, and uses only the existing return address. Only CF is a
result: 0=sent, 1=not sent. Other flags are unspecified. The byte is written
from L after a fresh not-busy sample; TX never reads RX.

The first operation reads the shared failure byte once. Any nonzero value,
including 1=pending report and 2=already reported, returns CF=1 before port
access. After 256 busy samples, the core tail-jumps directly to `uart_tx_fail`.
This assembly-time destination must:

- latch a nonzero state (1 for Classic), and perform immediate failure effects;
- return CF=1 with SP balanced;
- preserve E/HL/IX/IY, alternate registers and IFF; AF/BC/D may change.

There is no driver latch write before the custom destination. The real
SpecTalkZX `_uart_tx_fail` sets 1 and clears `_connection_state`,
`_sntp_init_sent` and `_sntp_waiting`, then sets `_status_bar_dirty` and CF.
Later sends in state 1 or 2 never reach it again. The default destination
also stores 1 (the previous driver used nonzero `0x41`); the public contract
remains nonzero=failure. Existing nonzero values remain unchanged on rejection.

The complete selectable example is [examples/classic_uart.inc](../examples/classic_uart.inc).
Its essential wiring is:

```asm
uart_tx_failed EQU _uart_tx_failed
uart_tx_fail EQU _uart_tx_fail
_ay_uart_send EQU uart_write_fast
uartRead EQU uart_read
    include "UartZX/src/divmmc_fast.inc"
```

Do not include `divmmc_vars.inc` when aliasing the application's byte. With
z88dk, import the three external dependencies and export `_ay_uart_init`,
`_ay_uart_send` and `uartRead`; EQU aliases to external symbols are covered
by the link test. sjasmplus can use the same example in a single scope.

The example retains **ten frame waits and 512 bounded startup reads**, plus
the core's guarded initial stale-byte read. The total is 523 status queries;
an unattached port returning a constant `0xFF` causes 523 data reads.
On a 48K floating bus, RX-ready varies with the display. `_frame_wait` retains
ownership of IY, interrupts and overlay handling. Deliberate init clears the
shared latch; it must accompany the application's existing recovery sequence,
never an automatic retry of a partly sent command.

`tests/test_classic.py` executes the linked example, the consumer's failure
body, its string loop and its inline SNTP digit sequence. It tests byte values
0/0x5A/0x80/0xFF, incoming carry both ways, IFF, alternate registers, stack,
E/HL, busy/timeout/absent ports, one shared-state read per send, failure effects
once, states 1/2, and failures at the first/middle/last byte of strings/blocks.
The compatible A wrapper has the same checks and preserves A/BC/DE/HL.

On a [stock ZX Spectrum](hardware.md#classic-zx) the CPU clock is fixed.
At 115200 baud, 8N1, one byte takes about 304 T on a PAL 48K or 308 T on
a PAL 128K. A pause can outlast the block reader's bounded polling window.
Advance by the number actually read and resume within the application's
deadline. The 512-poll flush is bounded too.

## Interleaving divMMC / ZX-Uno RX and TX

Include `divmmc_try_write_fast.inc` after the fast or compatible driver. With
the open core, place its failure destination first. Pass the TX byte in L.
`uart_try_write_fast` preserves DE/HL, IX/IY, alternate registers, IFF and
the failure latch. Test the returned flags before any instruction that changes them.

| Result | Flags | UART activity | T-states |
|---|---|---|---:|
| TX accepted | NC | One status sample and one data write | 136 |
| TX busy, RX empty | C, NZ, P (S=0) | One status sample | 97 |
| TX busy, RX pending | C, NZ, M (S=1) | One status sample | 97 |
| Previous TX failure | C, Z | No I/O | 47 |

On busy, BC holds `ZXUNO_REG` (0xFD3B) and L still holds the unsent byte.
If RX was pending, reserve a destination before consuming it. With exclusive
RX access, call `uart_read_sampled` with that BC (reload it if needed).
This entry in the existing scalar reader selects the data register and returns
the held byte in A, preserving DE/HL and the incoming carry. It issues no
status read and adds no code bytes. Use `uart_read` for a fresh readiness check
if another reader or initialization could have consumed the byte. When there
is no room, leave the byte held for CTS and keep the TX retry budget bounded.

The [duplex example](../examples/divmmc_duplex.inc) sends from HL/B while
storing received bytes at DE/C. B is the pending TX length and C is the free
RX capacity, both 0..255. With C zero it leaves the received byte in the UART
so CTS can hold the ESP. Each pending TX byte gets at most 16 attempts.
On return, keep the updated pointers and counts even on failure. If carry is
set and the latch is zero, HL still points to the byte to retry within the
application's deadline. A nonzero latch requires application recovery.
Continue servicing RX after TX finishes if the protocol expects more data.

For sustained duplex, use the [fast routine](../examples/divmmc_duplex_shared.inc).
It exports the same `divmmc_duplex_send` entry. Choose **one** of the two
includes. For a Classic build with the stock failure handler, use

```asm
    include "src/divmmc_fast_open.inc"
    include "src/divmmc_tx_fail.inc"
    include "src/divmmc_try_write_fast.inc"
    include "examples/divmmc_duplex_shared.inc"
    include "src/divmmc_vars.inc"              ; once, in writable RAM
```

If your driver already includes `divmmc_try_write_fast.inc` and defines
`uart_tx_failed`, add only the duplex include in the same module. The stock
build above assembles to 247 B of code and one byte of writable state.
If nothing calls `uart_write_fast`, `divmmc_core_try.inc` replaces the first
two includes and leaves 216 B.

The filename is historical. The fast loop checks RX and TX separately
so that each poll sees its own ready bit.
With RX space it can sample status up to three times for late input.
It checks TX before writing and limits status reads to 16 per pending TX byte.
Keep exclusive access to the UART, use separate buffers and enable ESP CTS.
An interrupt handler that changes the indexed register must restore it.
Consume any software-cached input first to preserve byte order.

| Duplex routine | Code | Steady T per pair in the model | Hardware kB/s per direction |
|---|---:|---:|---:|
| Compact (`divmmc_duplex.inc`) | 63 B | 420 | 8.301 |
| Fast (`divmmc_duplex_shared.inc`) | 157 B | 361 | 9.654 |

The [divTIESUS measurement](divmmc-ab.md#fast-duplex-on-divtiesus-2026-12-12)
covers 8192 B each way in 128 B calls at 3.5 MHz and 115200 baud. All four
pairs gained 16.30% throughput per direction. The fast version costs 94 B
more code, uses the same failure latch and needs at most six bytes of
internal stack, excluding the caller's return address and interrupts.

The current retry loop adds 5 T per continuing busy retry. With RX already
pending, its last TX sample moves from 2447 to 2497 T after entry.
[Regression tests](../tests/test_classic.py) inject long TX stalls up to
2496 T at a fixed CPU clock. The steady 361 T path and 16-sample limit are
unchanged. The physical figures above predate the retry adjustment.

Choose the compact loop when code space is tight. Sparse RX can make the
extra polls expensive. For one-way traffic use the corresponding block
routine. A protocol that alternates requests and replies may have little
overlap. [Compare the loops](divmmc-ab.md#single-launch-diagnostic) with
your UART and check application throughput separately.

## Next compatible adapter

Next's TX and RX-error contracts are unchanged. SpecTalkZX still needs its
application gate and first-failure transfer around the compatible A API:

```asm
_ay_uart_send:
    ld a, (_uart_tx_failed)
    or a
    scf
    ret nz
    ld a, l
    call uart_write
    ret nc
    jp _uart_tx_fail
```

Alias `uart_tx_failed` to `_uart_tx_failed`, omit its allocation from
`next_vars.inc`, and allocate `uart_rx_errors` separately unless its ownership
has been proved compatible. When providing your own state in place of
`next_vars.inc`, also allocate `uart_timing_cache: defb 0` in writable RAM.
`tests/spectalk_adapter.inc` retains this adapter and the ten-frame/512-read
initialization specimen. The tests still cover its 1/2 refusal and one-shot
effects. All send paths must pass through the
application boundary. If separate latches are used, transfer failures/effects
on every path and retain fail-stop until deliberate recovery. Do not retry a
partly sent command. Next RX obligations follow below.

## RX recovery owned by the application

`uart_read_raw` bypasses the **old** error latch gate, not error detection.
Next still captures clear-on-status-read overflow/framing bits in
`uart_rx_errors`, and a read that sees a new error returns CF=0 without
consuming a byte. A later raw read can continue. AY still drops a byte with
a bad stop bit and captures the error; it can also return a valid first byte
while latching a bad second one. divMMC raw/read are the same operation and
have no hardware error reporting; CTS flow control remains mandatory.

Every Next status reader, including `uart_write` and the fast block sender,
retains RX errors. **CF=0 from TX says nothing about RX integrity.** A central
consumer boundary must examine/transfer `uart_rx_errors` after TX as well as
RX, before handing subsequent data to a parser. Preserve a received byte
and its CF while doing so. Code that reads status directly must also capture
its error bits using `uart_latch_rx_error`; the core header shows the exact
mask/compare sequence. That helper preserves registers and flags.

SpecTalkZX's existing `_next_uart_status` also signals that cached ring
indices must be reloaded after a gap. An adoption must preserve this effect,
not merely return the driver CF. Keep the current application policy:

- For resident IRC RX, mark the loss boundary with NUL (or replace the newest
  byte when the ring is full), preserving whole queued lines. Discard the
  damaged line through LF. Never consume a byte without ring room.
- ABOUT owns direct RX. Transfer the loss into its direct-consumer state;
  do not leave a marker for a ring parser that does not own that stream.
- UDP must reject the entire response when any gap occurs, including an
  error noticed while sending its command. Clear its transaction gap only
  at the existing transaction boundary, not after each read.

Once errors have been recorded in application-owned loss state, a bounded
raw drain can discard the uncertain tail. SpecTalkZX currently uses at most
1024 hardware bytes/polls and stops on FIFO empty; it does not wait for
silence. Continue that approach. A raw CF=0 can itself mean a newly detected
error, not an empty FIFO: inspect and transfer newly latched bits before
treating CF=0 as empty. Clear the driver's bits only after transferring them;
if a new error appears during the drain, clear/record it and continue within
the same budget. If the budget expires, keep the application stream invalid
and retry/resynchronize later. Preserve failure state until a clean boundary;
do not deliver the remaining tail as an intact response.

There is no need to link or call `uart_flush` in this critical path. It is an
optional explicit discard policy. On Next, 2048 consecutive samples must
show an empty FIFO and no new framing or overflow error. A byte, an error,
or both in one sample restart the window and count once toward the limit.
The 4097th such sample ends the flush with reads still gated. Both routines
ignore the persistent BREAK level when counting clean samples.
`uart_init` is not a substitute for RX
recovery either: it also clears fail-stop, resets TX FIFO and resets baud.

For a caller that wants the driver's quiet-window policy with bounded total
work, select `next_flush_budget.inc` after `next_core.inc` (or `next.inc`).
`uart_flush_budget` takes DE = total status samples, 1..65535, with 0 meaning
65536. Every poll counts. A byte or a new RX error restarts only the
`UART_FLUSH_QUIET` window. Use a budget
at least that large (2048) to allow success. A byte with a new error in the
last poll of each quiet window can keep ordinary `uart_flush` busy for about
15.6 seconds at 28 MHz or 125 seconds at 3.5 MHz before it returns failure.
For example, DE=4096 limits one call to 4096 status reads, even with one
byte near the end of every quiet
window. Smaller budgets always fail to establish silence. This is a work
bound. Interrupts, contention and wait states add elapsed time.

CF=0 means the quiet window completed and `uart_rx_errors` is clear. CF=1
means recovery remains incomplete. Both flush routines retain the observed
RX error bits and set `UART_RX_OVERFLOW`. Guarded RX stays blocked.
Handle UI/deadlines between calls; finish a later flush before reopening the
stream. No quiet-window progress is retained between calls. The routine
destroys A/BC/DE, preserves HL and IFF, adds 51 code bytes and no state.

Do not blindly alias `uart_rx_errors` to `_next_uart_gap`. They currently
have different representations and lifetimes: a hardware bitmap versus a
transaction/parser notification. Reuse storage only if all reads accept a
nonzero bitmap, all consumers use raw reads, and no clear loses an unreported
gap. Otherwise retain the one-byte capture latch and explicitly transfer
it; the additional byte preserves a different responsibility.

## Simultaneous Next RX and TX

The driver does not own a ring or call application code. A generic block
send does not receive while sending; a faster sender changes the time budget
but does not remove this obligation. Count the interval through the first
subsequent RX data read. In the model at 2 Mbaud and 28 MHz, with the
first RX byte at T=0 and empty FIFOs, a fast write of 574 bytes returns
at T=71,578 with RX full. An immediate CALL to `uart_read_block_now` reads
the first byte at T=71,677, only 3 T before the next arrival. With 575
bytes, RX overflows before the fast sender returns. At 115200 baud and
3.5 MHz, a generic 575-byte send leaves too little time for the next RX
call. With 128 bytes pending, even a 512-byte send overflows. There is
no fixed safe TX chunk size.

Keep the TX buffer clear of the active stack. `uart_write_block_fast`
uses no internal stack with a ready FIFO and no RX errors. A full FIFO
can use up to 14 bytes if an RX error occurs during the wait, excluding
the caller's return address and interrupt handlers.

For initial RX occupancy R, baud b, CPU frequency f and a receive-free
interval T in CPU T-states, require

`R + ceil(T * b / (10 * f)) + margin <= 512` for 8N1.

Include caller work, interrupt service, contention and wait states in T.
If R is unknown, drain first; if the application ring has no room, stop,
parse existing data or declare a loss explicitly. A larger TX FIFO does not
increase the RX budget. RX service must sustain at least `b/10` bytes/s on
average, not only meet one chunk deadline.

After board checks and successful ESP RTS/CTS negotiation, `next_flow.inc`
lets the hardware throttle arrivals when the FIFO fills. A slower parser can
then reduce throughput instead of overflowing the UART FIFO; the no-flow
occupancy equation above describes the fallback path. Continue receiving during
TX retries, preserve error capture and bound every transaction: FIFO flow does
not provide an application buffer, parser recovery or a network deadline.

The assembled test consumer `tests/next_duplex.inc` drains up to 32 bytes
**before every one-byte TX** into a linear buffer. A ring consumer supplies
only its contiguous free space, updates the producer index and checks errors.
The model preserves all bytes with initial R=128 and R=480, 1024 additional
RX bytes and a 512-byte send at:

| Baud / CPU | Approximate T-states per arriving byte |
|---|---:|
| 9600 / 3.5 MHz | 3646 |
| 115200 / 3.5 MHz | 304 |
| 115200 / 28 MHz | 2431 |
| 2000000 / 28 MHz | 140 |

At 2 Mbaud/28 MHz, use the optional `uart_read_block` (61 T/byte while
data is queued) or an equally measured application drain: the guarded
single-byte read plus bookkeeping is too slow. This test uses no competing
ISR, physical wait states or full application ring. It demonstrates a
schedule, not a universal safe chunk size or throughput guarantee.

For a duplex loop that must return to TX as soon as RX is empty, include
`next_read_block_now.inc` after the core or full driver. Call `uart_read_block_now`
with HL = destination and B = contiguous room (1..255, or 0 for 256). HL
advances past the bytes stored, D is the remaining room, and carry means full.
On a partial return, check `uart_rx_errors` before delivering the bytes.
An existing error prevents all port reads. A new error is latched before the
driver consumes the affected sample's data. The driver preserves E and IFF.

With one queued byte, room for two and no further arrivals, this call takes
150 T-states in the Z80 model. The gap-tolerant `uart_read_block` takes 5404
while polling for a second byte. An initially empty FIFO costs 86 and 66 T
respectively. A full, already queued 256-byte block takes 16434 and 15680 T,
excluding interrupts and hardware wait states.

At 28 MHz and 2 Mbaud the budget is 140 T per simultaneous RX/TX byte pair
on the wire (`10 × divisor` = 140–170 T across `NextReg 0x11` indices `0..7`).
For two bytes each way in the zero-wait Z80 model, `uart_read_block_now` uses
128 T and `uart_write_block_fast` uses 117 T in their steady loops. That leaves
35 T out of 280 for calls, setup, waits and processing.
In `test_fast_duplex_with_pending_input`, 480 B were queued before 32 KiB of
new input and 32 KiB of output. Draining up to 128 B before each 128 B send
preserved the stream with 17 T per CALL and 100 T extra work per iteration.
Sending the first block before draining lost input. This is a finite model
test with no CTS stalls or physical waits.

On Next core `3.02.03` (`b047011`, [28 MHz wait states](hardware.md#28-mhz-wait-states-and-2-mbaud-rx-budget)),
every SRAM or Bank 5 read (`cpu_rd_n = '0'`, both M1 opcode fetches and
operand/data reads) adds `+1 T` at 28 MHz (`cpu_speed = "11"`):
`uart_read_block_now` rises from 64 model T/byte to 78 calculated T/byte
(`64 + 14` memory reads). Inline byte-by-byte RX loops that add per-byte work
such as inline CRC table lookups or bitwise updates can cross the 140 T/byte
wire budget once those wait states apply and overflow the 512-byte RX FIFO
without RTS/CTS.

For tight-budget consumers without hardware flow control or `zxnDMA` (`0x6B`),
`next_read_near_full.inc` (`34 B`, `0 B` extra RAM) exports
`uart_read_near_full`: it rejects entry if `uart_rx_errors != 0` or if
`UART_RX_NEAR_FULL` (`0x08`, `>= 384 B`) is clear, drains `B` (`1..255`,
`0 = 256`) bytes via `INI` at 34 model T/byte (41 calculated T/byte on core
`3.02.03`) without per-byte status polling, `DI`, or `0x6B`, and re-samples
`0x133B` once at the end to latch any mid-burst overflow/framing error.
`UART_RX_NEAR_FULL` is exported by `next_core.inc` (and `next_core_try.inc`).
Single RX/status owner precondition: because `uart_read_near_full` never
masks interrupts, the caller must guarantee exclusive UART0 RX and status
ownership (no concurrent ISR or DMA draining `0x143B`, resetting FIFOs via
`0x163B`, or reading `0x133B` — concurrent RX reads can silently underflow
the FIFO into `0x00` bytes, and concurrent `0x133B` reads clear sticky
hardware error bits before the post-burst re-sample).

| RX burst / immediate leaf | Code | Model T/B | 28 MHz calc T/B (3.02.03) | `DI` / `0x6B` | Validation status |
|---|---:|---:|---:|---|---|
| `uart_read_block_now` (`next_read_block_now.inc`) | 30 B | 64 | 78 | No / No | Model only (30 B rewrite postdates 2026-12-01 HW run) |
| `uart_read_near_full` (`next_read_near_full.inc`) | 34 B | 34 | 41 | No / No | Model only (physical Next HW pending) |
| `uart_dma_read_block` (`next_dma_block.inc`) | 88 B | 529–542 setup | 6 bus (`dma.vhd` 3+3) + setup | Yes / Yes | 1.0.0 body (`123 B`) verified on 3.02.04; 88 B rewrite model only |

For RX progress **even when TX stalls**, preserve SpecTalkZX's scheduling
outside the writer: service RX with room, attempt TX and publish RX faults.
Select `next_try_write.inc` after the core or full include and call
`uart_try_write` with A = byte. It takes at most one status sample, captures
its RX errors and queues only when there is room. CF=0 means queued; CF=1
with `uart_tx_failed=0` means temporarily full, so keep the byte/pointer and
service RX before retrying. CF=1 with a nonzero latch means a previous
blocking write failed; no status port is touched in that case. Busy never
sets the TX failure latch. A/BC/DE/HL and IFF are preserved; cost is 32 code
bytes and no state. Publish RX faults even when TX succeeds or is busy.

If `uart_try_write` is the only single-byte transmitter, select
`next_core_try.inc` instead of `next_core.inc`. It is the same code without
the blocking `uart_write`: only the send and failure exits that
`uart_try_write` shares remain. The core takes 143 B instead of 192 B, 175 B
with `next_try_write.inc`, and a test holds the shared bytes alike.
`next_write_block.inc` and `send.inc` call `uart_write` and need
`next_core.inc`; `next_auto.inc` always includes `next_core.inc`.

Use an application deadline/poll budget; on exhaustion invoke the existing
TX failure/disconnect path and stop. One TX owner must serialize UART writes.
The bounded blocking writer of `next_core.inc` remains available, but its full timeout
can itself exceed the RX FIFO's fill time. One-byte scheduling alone cannot
guarantee RX continuity through a stuck transmitter. The regression services
RX between immediate attempts with TX stuck full and preserves 1024 incoming
bytes at 140 and 304 T-states/byte. It uses a linear buffer with room and no
competing work; an application must establish its own ring and timing budget.

### Polling and interrupt-driven games

Choose a single RX owner. [The polling step](../examples/game_frame_loop.inc)
takes a byte budget per call. At 50 Hz one call can drain at most 255 B per
frame, while 2 Mbaud 8N1 delivers 4000 B in that time. The empty hardware
FIFO covers 2.56 ms. With flow off, the 28 MHz regression feeds the same
4000 B to two schedules. One call per frame overflows. Polling every 17920 T
with a budget of 128, TX idle and a batch copy via `uart_ring_read` preserves
all bytes. A slower consumer needs pacing or negotiated flow control.

Those figures are for the Next. The divMMC / ZX-Uno UART holds one byte per
direction and the next takes about 304 T, longer than either loop takes to
sample again. A call therefore usually moves one byte each way, whatever its
budgets: about 50 B/s per direction at one call per 50 Hz frame. For
continuous traffic use `uart_read_block`, or a
[duplex loop](../examples/divmmc_duplex_shared.inc) for both directions at once.

For [Hardware IM2](../examples/next_im2_rx.inc), set up the interrupt vector
as described in [the ISR header](../src/next_im2_ring.inc). Reserve 20 B of
stack for the ISR including the interrupted PC. Under DI initialise the
ring, then call `game_im2_service` to arm RX available. In normal operation
only the ISR drains RX. Consume data with `uart_ring_read` in the main loop
and save its result. Under DI call `game_im2_service` after each batch,
including empty reads, then restore interrupts. The [UART receiver](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/serial/uart_rx.vhd)
discards a frame with a bad stop bit, so that fault alone cannot trigger
RX available. While armed the service samples status once, latches errors
and leaves all data in the FIFO. If the ISR paused during a copy, the
service enables the source before draining residual bytes on re-arm.
The example changes NextReg selection.

`uart_im2_disable` masks new requests but does not cancel one already
latched. After a call under DI the ISR can still run once when interrupts
return, and it moves bytes from the FIFO into the ring. Before polling RX
directly or reusing the ring page, run `EI` and `NOP`, then empty the ring.

Carry set means RX is paused. If `uart_rx_errors` is clear, free space and
retry. On an error, keep RX masked, discard invalid protocol state, recover
the UART and resynchronise before re-arming. Serialise TX status reads with
the ISR because both update the error latch. Prefer one `uart_try_write`
per short critical section. Keep DMA off this UART while IM2 owns it.

## Next TX completion and effective fast rates

Select `next_tx_idle.inc` after the Next core or full include. `uart_tx_idle`
returns CF=1 when status bit 4 says both FIFO and serializer are idle; CF=0
while bytes remain queued or on the wire. It samples once, keeps RX errors,
destroys A/BC and preserves DE/HL/IFF. Cost: 18 code bytes, no state. It does
not clear `uart_tx_failed` or consume RX. Only use it on cores supporting
that status bit; NextSync guards its wait at core 3.01.10. The caller bounds
the wait, services RX and ensures no writer queues more data before changing
baud or resetting. Neither baud setter waits for TX.

Call `uart_init` at startup before enabling interrupts. It saves the video
timing in `next_vars.inc` and refreshes it on every initialization.
[NextReg 0x11](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/nextreg.txt)
is writable only in configuration mode. The usual table call then takes
163 T, makes three UART writes and leaves interrupts and NextRegs alone.

```asm
    ; After switching the ESP
    ld hl, uart_baud_2000000
    call uart_set_baud
```

With zeroed state, a first `uart_set_baud` before `uart_init` samples and
saves the timing without resetting the FIFOs or clearing failure latches.
Only this first use and `uart_init` protect a NextReg select/read pair.
If interrupts are enabled on entry, the 46 T from DI through IN can hide
a short IRQ pulse. Both restore the incoming interrupt state. An NMI must
preserve NextReg selection during the sample.

Both `uart_init` and `uart_set_baud` return the table offset in DE
(`2 * timing`). If HL already points to one little-endian 14-bit divisor,
`uart_set_divisor` writes it in 110 T and preserves DE, without accessing
NextRegs or masking interrupts. Keep the table mapped and give the driver
exclusive UART access across both divisor writes.

For the two fast divisor tables, optional `next_baud_khz.inc` supplies
`uart_baud_khz_1152000` and `uart_baud_khz_2000000`: eight 16-bit values each,
indexed by `NextReg 0x11 & 7`, with the same clock order as the divisor tables.
Render the selected integer in decimal and append three zeroes when forming
the application's ESP command. Use the [actual timing index](hardware.md#cpu-video-and-baud-rates)
from `uart_init` even on HDMI. For example, index 7 (27 MHz) at the nominal
2 Mbaud setting gives 1929, so ask the ESP for 1929000 before following with
the corresponding divisor. The divisor produces approximately 1928571 baud;
this metadata is rounded to the nearest kHz, not an oscillator measurement.
All 16 combinations are tested against the actual divisor tables; rounding
differs by at most 500 baud and below 0.05%. Both metadata rows cost 32 bytes,
zero code and no writable state; slower rates and AT formatting stay out.

Baud changes still require the consumer's protocol: complete old TX, send the
ESP command at its current rate, handle its response/transition, change the
FPGA divisor, probe the new rate and recover if needed. A missing response
does not prove that the ESP rejected the change. The detailed
[NextSync comparison](external-comparisons.md#1-nextsync-original-and-zx-next-unite-derivative)
also covers flow negotiation, which remains application-owned and disabled
by default in UartZX. No command or hardware flow setting is applied by these
two optional includes.

## Optional Next hardware flow controls

Include `next_flow.inc` after `next_core.inc` or `next.inc`. It supplies
`uart_flow_enable` and `uart_flow_disable`, with no input parameters or success
result. Both target the ESP UART, change only frame-register bit 5 and restore
the previous ESP/Pi selection. They do not latch prescaler bits or change
either baud divisor. Frame size, parity, stop bits and break remain unchanged.
Call after initialization with frame reset clear; neither helper clears FIFOs,
consumes RX/TX data, reads status or clears hardware/software error latches.

The sequence saves IFF, disables maskable interrupts around select/read/modify/
write/restore, and restores IFF on exit. HL/IX/IY and alternate registers are
preserved; AF/BC/DE are destroyed. Cost: 32 code bytes, zero persistent state
and two temporary stack bytes. NMI handlers must not access UART registers
during the sequence. There are no waits, AT commands or capability probes.
The compatible full include and minimal core do not pull this leaf in;
`uart_init` still selects the ESP, resets FIFOs and sets 8N1 with flow off.
For a separate z88dk object, export the selected entry points with PUBLIC as
for the other optional leaves.

The caller owns the operational sequence:

1. Check [ESP control lines on the target PCB](hardware.md#uart-and-flow-control).
   Issues 4 and 5 expose both lines. Issue 2 lacks them. Check GPIO routing,
   core and ESP firmware, and keep flow off if support is unknown.
2. Keep FPGA flow off while configuring the ESP for RTS+CTS. If baud changes,
   use the old-rate drain/new-rate probe sequence above. Confirm the command
   and working communication before calling `uart_flow_enable`.
3. Continue servicing RX and bounding TX waits. Flow can legitimately pause
   TX for a long time; `uart_try_write` lets the application keep progressing.
4. On teardown or failed negotiation, call `uart_flow_disable` before the
   application's ESP restore/reset/fallback path. Clearing flow can release
   queued TX bytes: the caller must own that queue/transaction decision.
   This does not clear `uart_tx_failed` or establish a new valid RX stream.

Enabling a bit is not evidence that the board or ESP accepted flow control.
The regression model covers both UARTs' frame/select readback, all 128 frame
configurations with reset clear, both initial UART selections and IFF states,
repeat enable/disable, divisor preservation, unchanged queued traffic/error
state, and interrupt exclusion for every control-port access. It does not
simulate RTS/CTS electrical timing or validate negotiation with a real ESP.

The separate [hardware probe](next-probe.md) did validate RX backpressure on one
real Next on 2026-11-17: 4096 bytes arrived intact at 115200 and 2000000 after a
ten-frame RX pause with flow enabled; both no-flow controls overflowed. All four
2048-byte TX patterns matched on the host. This is a bounded board-specific
experiment, not evidence for every board, sustained duplex or forced TX stalls.

A later [sustained duplex run](next-probe.md#observed-sustained-duplex-run-2026-11-17)
completed five minutes per rate on the same Next: all 1492 chunks passed, totaling
12222464 B into the Next and 3055616 B back, with RX service overlapping payload
TX in every chunk and no UART errors. This extends the evidence to the probe's
paced workload; symmetric saturation, forced CTS stalls, other boards and
consumer adoption still require separate checks.

The library integration consists of selecting `next_flow.inc` with the existing
`next_try_write.inc`, `next_flush_budget.inc`, `next_tx_idle.inc` and optional
baud metadata as needed. Their public entry points, register/IFF contracts and
costs are documented and checked with both assemblers and separate-object
links. Capability checks and ESP AT setup remain explicit caller operations;
the diagnostic NEX supplies a hardware-validation caller. See the
[one-launch battery](next-batch.md) for extended validation of these same leaves.

[`examples/next_flow_uart.inc`](../examples/next_flow_uart.inc) supplies that
selection as one include: core, immediate TX, budgeted recovery, wire-idle query,
flow controls, effective-rate metadata and the 2000000 divisor table. It emits
373 code/read-only bytes. Allocate `next_vars.inc` separately in writable RAM
(three bytes). The example adds no entry points or state of its own. Its regression
assembles identical bytes with sjasmplus/z88dk and links code and state in
separate objects. Flow remains opt-in after board/ESP negotiation.

## One receive step on all three backends

[`examples/receive_once.inc`](../examples/receive_once.inc) provides
`receive_step`: HL points to writable room for one byte. Call it directly on
each application iteration. CF=1 stores a byte and advances HL; CF=0 leaves
HL and the destination alone. The caller must bound the destination before
each call and own the overall receive deadline, parsing and recovery.

| Backend | Scheduling and recovery |
|---|---|
| divMMC / ZX-Uno | Read is immediate and preserves IFF. Flush makes 512 fixed polls and returns success; it does not certify silence or the end of a response. |
| Next | Read is immediate and preserves IFF. On `uart_rx_errors != 0`, stop delivery and recover. Use immediate TX attempts to keep servicing RX during TX stalls. |
| AY | Call read even when `uart_ready` reports CF=0: ready sees only the cached second byte and never opens CTS. A read may wait about 3.9 ms with interrupts off and returns with them enabled. Music must keep R7 bit 6 set. |

On AY, an incomplete flush sets `UART_RX_RECOVERY=0x80`; a bad stop bit sets
`UART_RX_FRAMING=0x40`. A raw read can leave both bits set (`0xC0`).
Test for nonzero to gate the stream. A completed flush or reinitialization
clears both bits.
Raw-read users still own error transfer and resynchronization. The example
is assembled with both assemblers and run with each backend, including AY's
ready=false before receiving the ESP's first byte and the differing IFF exits.

## Reset, waits and overlays

Next `next_reset.inc` provides `uart_esp_reset_assert` and
`uart_esp_reset_release`. Each preserves IFF and HL/IX/IY, clobbers AF/BC/D,
serializes the NextReg pair against maskable interrupts and returns without
waiting. The caller owns the hold interval and boot wait; it can use the
resident `_frame_wait` with its existing IY/overlay rules. An NMI handler must
not change NextReg selection during the pair. Assert writes NextReg 2=0x80,
release writes 0: **both ESP and expansion bus reset**. Account for storage
or other expansion devices; do not pulse during overlay I/O that depends on
them. Reinitialize UART state after reset before resuming traffic.

In the current Next overlay path, SpecTalkZX's `_frame_wait` suspends the
overlay, saves IY, uses IY=0x5C3A while interrupts are enabled for HALT, then
restores IY/overlay and returns with interrupts disabled. Keep that path;
do not substitute raw HALTs with an overlay still mapped. The new reset
controls preserve that disabled state. Their saved AF uses two temporary
stack bytes; the legacy frame reset's peak stack grows by two bytes, with
no added persistent state. Keep the reset code and stack resident across
the wait and any overlay suspension.

The compatible `next_esp_reset.inc` includes these controls and retains
`uart_esp_reset`: 25 HALTs, interrupts enabled on entry/return, no boot wait.
It still assumes frame interrupts; another interrupt source shortens the
hold. Include either reset file, not both. divMMC and AY cores never reset
the ESP or wait for boot. AY init still returns with interrupts enabled.

## Evidence limits

Assembly sizes, separate-object links, error/ABI/timing tests and FIFO/AY
models are local verification. No consumer was migrated, no complete
SpecTalkZX link or overlay budget was validated. Physical Next UART RX/TX and
RX flow have the measured evidence linked above. Next RX service
under stalled TX is covered by the linear-buffer model; a real consumer,
especially a full ring, still needs its own regression/hardware evidence.
The [complete Next battery](next-batch.md#completed-repaired-battery-2026-11-17)
passed 44 cases, including actual CPU selections at both UART rates, 50/60 Hz,
the injected recovery checks and two hours of symmetric endurance.
The timing cache, interrupt sweeps and IM2 framing-error recovery have
only been tested in emulation. The last Next runs are of 2026-12-01. The
current code of the block leaves, the ring and both its drains, the DMA leaf,
the IM2 handler, `uart_tx_idle` and `uart_write` with a full FIFO or an RX
error is later than them. The Next battery did not cover bus resets
or a VGA/HDMI clock sweep. For the separate divTIESUS results see the
[duplex comparison](divmmc-ab.md#fast-duplex-on-divtiesus-2026-12-12).
The Next runs of 2026-11-17 predate the 2026-11-22 size pass. Of the routines the probe uses, that pass changed
the code of `uart_init`/`uart_set_baud` (divisor write), `uart_read` and
`uart_read_raw` (the error exit), `uart_flush_budget`, `uart_try_write` and the
flow controls. Model comparisons between `c608493` and `79a94b1` found the same
port accesses in the same order. The subsequent flush correction is covered by
emulator regressions for errors on an empty FIFO and recovery at the sample limit.
Consumer adoption is outside this library
validation. AY's existing provenance/licence qualification in the README remains.
[External comparisons](external-comparisons.md) distinguish
executed routine specimens from inspection, historical documentation and
unvalidated complete applications.
