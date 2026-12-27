# UartZX

**English** | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md)

Shared Z80 assembly ESP Wi-Fi UART drivers and `z88dk` C bindings for ZX Spectrum (divMMC/ZX-Uno, ZX Spectrum Next, AY-3-8912) behind one portable API.

| Backend | Hardware & baud | Minimal core | Compatible full | State RAM | Previous test results |
|---|---|---:|---:|---:|---|
| **divMMC / ZX-Uno** | `#FC3B`/`#FD3B` (divTIESUS, ZX-Uno), fixed `115200` | `77 B` | `167 B` | `1 B` | Physical divTIESUS at 3.5 MHz · [sustained duplex](docs/divmmc-ab.md#fast-duplex-on-divtiesus-2026-12-12) `9.654 kB/s` per direction (`+16.30%`) |
| **ZX Spectrum Next** | Internal UART `#133B`–`#163B`, `9600`–`2000000` | `192 B` | `350 B` | `3 B` | Physical Next (`core 3.02.04`, `2 Mbaud`): `44/44` battery, `5 min` duplex, `80.0 KiB/s` ring, `zxnDMA` RX, `47.06 KiB/s` IM2 |
| **AY-3-8912** | Bit-banged port A, fixed `9600` (`48K`/`128K`) | `332 B` | `433 B` | `3 B` | Bit/frame-exact emulation (`48K`, `128K`, ±2.5% drift); hardware probe pending |

[Hardware reference](docs/hardware.md) · [Español](docs/hardware.es.md) — ZX models and fixed clocks, Next KS1–KS3, divMMC boards and UARTs.

---

## Choose your setup

| Your goal | What to include / link | Code + state | Notes |
|---|---|---:|---|
| **C program (`z88dk`: `sccz80`, `sdcc_iy`, `sdcc_ix`)** | [uartzx.h](bindings/z88dk/uartzx.h) + the library built from [uartzx_next.lst](bindings/z88dk/uartzx_next.lst), [uartzx_divmmc.lst](bindings/z88dk/uartzx_divmmc.lst) or [uartzx_ay.lst](bindings/z88dk/uartzx_ay.lst) | From `+88 B` (divMMC), `+218 B` (Next), `+358 B` (AY) | The linker takes only what the program calls (figures: `init` + `read` + `write`, `zsdcc`); all UART logic stays in Z80 ASM; see [z88dk C bindings](bindings/z88dk/README.md) |
| **ASM that sizes itself (`sjasmplus`)** | `src/<backend>_auto.inc` + `src/<backend>_vars.inc` | Core + referenced leaves | `IFUSED` assembles an optional leaf only when the program references its entry point; same bytes as picking the leaves by hand |
| **Drop-in ASM across backends** | `src/<backend>.inc` + `src/send.inc` + `src/<backend>_vars.inc` | `191–457 B` + `1–3 B` | Identical entry points across divMMC, Next, AY |
| **Next bulk transfers (`2 Mbaud`, RTS/CTS)** | `next_core.inc` + `next_vars.inc` + `next_baud_khz.inc` + `next_baud_2000000.inc` + `next_flow.inc` + `next_write_block.inc` + `next_read_block_now.inc` + RX by `next_dma_block.inc`, or by `ring256_init.inc` + `ring256_read.inc` + `next_ring256_fast.inc` + `ring256_vars.inc` | `+278 B` (DMA) or `+298 B` + `3 B` + `256 B` ring | Use CPU TX. Drain the DMA tail with `uart_read_block_now` or consume ring batches with `uart_ring_read`. |
| **Next asynchronous RX via IM2 (`core >= 3.02.00`)** | `next_core.inc` + `next_vars.inc` + `next_read_block_now.inc` + `ring256_init.inc` + `ring256_read.inc` + `next_ring256_fast.inc` + `next_im2_ring.inc` + `ring256_vars.inc` + `next_im2_rx.inc` | `+263 B` + `3 B` + `256 B` ring | Only the ISR drains RX while armed. After each `uart_ring_read`, even an empty one, call [`game_im2_service` under DI](examples/next_im2_rx.inc) to catch framing errors and re-arm as needed. |
| **Next or Classic polling** | `GAME_RING_DRAIN` + `GAME_TRY_WRITE` + `game_frame_loop.inc` | `+29 B` | For paced messages only. On divMMC / ZX-Uno a call usually moves one byte each way. At 2 Mbaud, service RX between frames or negotiate RTS/CTS. See the [polling example](examples/game_frame_loop.inc). |
| **Classic tight RAM or interleaved duplex** | `divmmc_fast.inc` + app fail handler (`examples/classic_uart.inc`), add `divmmc_try_write_fast.inc` for duplex | `88 B` + `1 B` (`+25 B` duplex) | [Standard](examples/divmmc_duplex.inc) (`63 B`). [Fast sustained duplex](examples/divmmc_duplex_shared.inc) (`157 B`). |
| **AY keeping tone/noise music settings** | `ay_init_keep_mixer.inc` before `ay_core.inc` | `+43 B` | Preserves PSG mixer register bits outside port A |

---

## Installation

For maintained projects, pin UartZX as a Git submodule at a reviewed commit (see [consumer dependency guide](docs/dependency-integration.md)):

```sh
git submodule add -b main https://github.com/IgnacioMonge/UartZX.git vendor/UartZX
git -C vendor/UartZX checkout --detach 934da08dca98442db2d79745d56c9e54549d6898
git add .gitmodules vendor/UartZX
```

To copy `src/` directly instead, keep the `src/` directory layout intact. For `z88dk-z80asm`, pass `-IUartZX/src` so nested includes resolve; `sjasmplus` resolves them relative to the including file.

---

## Quick start

### Assembly (`sjasmplus`)

This `sjasmplus` example sends `AT` on an idle connection and returns `CF=1` after a complete `OK\r\n` line (ignoring echoes or leading blank lines). Pick the poll budget in `DE` for your CPU clock and ESP deadline:

```asm
start:
    call Uart.uart_init
    call Uart.uart_flush        ; drop whatever the ESP said while booting
    ld hl, command
    call Uart.uart_write_string
    jr c, unconfirmed
    ld hl, reply + 2            ; already at the start of a line
    ld de, 16384                ; total polls, including those that find data
wait:
    call Uart.uart_read         ; preserves HL and DE
    jr nc, next_poll
    cp (hl)
    jr z, matched
    ld hl, reply                ; a new CR can start the next line boundary
    cp (hl)
    jr nz, next_poll
matched:
    inc hl
    ld a, (hl)
    or a
    jr z, confirmed
next_poll:
    dec de
    ld a, d
    or e
    jr nz, wait
unconfirmed:
    or a                        ; CF=0 on timeout or failed TX
    ret
confirmed:
    scf
    ret

command:
    defb "AT", 13, 10, 0
reply:
    defb 13, 10, "OK", 13, 10, 0

    module Uart
    include "UartZX/src/divmmc.inc"
    include "UartZX/src/send.inc"
    include "UartZX/src/divmmc_vars.inc"
    endmodule
```

### Assembly (`z88dk-z80asm`)

State files are zero-initialized, so place them in `bss_user` (RAM):

```asm
    SECTION code_user
    PUBLIC uart_init, uart_read, uart_ready, uart_write, uart_flush
    PUBLIC uart_read_block, uart_write_string, uart_write_block
    INCLUDE "UartZX/src/next.inc"
    INCLUDE "UartZX/src/send.inc"
    SECTION bss_user
    INCLUDE "UartZX/src/next_vars.inc"
```

### C (`z88dk`)

Include `bindings/z88dk/uartzx.h`, build the backend's module list (`uartzx_next.lst`, `uartzx_divmmc.lst` or `uartzx_ay.lst`) into a library once, and link it: only the routines the program calls reach the binary.

```sh
# Once per backend (next, divmmc or ay); -O keeps the objects out of UartZX
z88dk-z80asm -IUartZX/src -IUartZX/bindings/z88dk -Obuild/uartzx \
    -xbuild/uartzx_next.lib @UartZX/bindings/z88dk/uartzx_next.lst

# ZX Spectrum Next (zsdcc, IY-free) or sccz80 (-clib=new)
zcc +zxn -vn -clib=sdcc_iy -IUartZX/bindings/z88dk main.c -Lbuild -luartzx_next -o app -create-app

# Classic Spectrum: divMMC / ZX-Uno (-luartzx_divmmc) or AY (-luartzx_ay)
zcc +zx -vn -clib=sdcc_iy -IUartZX/bindings/z88dk main.c -Lbuild -luartzx_divmmc -o app -create-app
```

See [bindings/z88dk/README.md](bindings/z88dk/README.md) for the C API, aligned 256-byte ring setup, measured sizes, and the single-object build of earlier releases (`uartzx_<backend>.asm`).

### Minimal compatible selections

For **divMMC / ZX-Uno**:

```asm
    include "UartZX/src/divmmc_core.inc"
    include "UartZX/src/divmmc_vars.inc"
```

On **ZX Spectrum Next**, `uart_init` saves the video timing. [`uart_set_baud`](docs/integration.md#next-tx-completion-and-effective-fast-rates) reuses it without masking interrupts. Both cores include the `115200` table and `uart_set_divisor` for a preselected table entry.

```asm
    include "UartZX/src/next_core.inc"
    include "UartZX/src/next_vars.inc"
```

For **AY-3-8912**:

```asm
    include "UartZX/src/ay_core.inc"
    include "UartZX/src/ay_vars.inc"
```

- **Minimal Classic fast TX (L-input):** use `divmmc_fast.inc` (`uart_write_fast`: preserves `E`/`HL`, `0 B` internal TX stack, `143 T` per ready byte; see [examples/classic_uart.inc](examples/classic_uart.inc), `88 B` total). Add `divmmc_try_write_fast.inc` for interleaved RX/TX ([flag contract](docs/integration.md#interleaving-divmmc--zx-uno-rx-and-tx)).
- **Let the assembler choose (`sjasmplus`):** `include "UartZX/src/<backend>_auto.inc"` in place of the selections above assembles the core plus only the optional leaves whose entry points the program references (`IFUSED`); add the same `_vars.inc` files.
- **Do not mix** a full backend (`<backend>.inc`) with optional leaves it already includes.

---

## API and costs

Every backend exposes the same portable core (exact register contracts and T-states live in each `_core.inc` header and [docs/design.md](docs/design.md)):

| Routine | In | Out |
|---|---|---|
| `uart_init` | — | Driver ready, latches cleared |
| `uart_read` | — | `CF=1, A=byte`, or `CF=0`: empty or blocked by RX error |
| `uart_read_raw` | — | Reads bypassing prior RX errors while still latching new ones |
| `uart_ready` | — | `CF=1` when `uart_read` has a byte waiting (non-destructive). On AY it only sees a second byte already held: poll with `uart_read` |
| `uart_write` | `A=byte` | `CF=0` sent, `CF=1` failed; preserves `A, BC, DE, HL` |
| `uart_flush` | — | Discards pending input and clears RX errors on success (`CF=1` if timed out) |
| `uart_read_block` | `HL=buf, B=room` | `HL=next, D=room left, CF=1` if full |
| `uart_write_string` (`send.inc`) | `HL=NUL text` | `CF=1, HL` at unsent byte on failure |
| `uart_write_block` (`send.inc`) | `HL=data, BC=len` | `CF=1, HL, BC` at unsent byte on failure |

### Optional costs

Each optional code leaf adds the bytes below and **0 B** of extra RAM unless noted (`ring256_vars.inc` adds `3 B` plus an app-owned page-aligned `256 B` buffer). Constants emit no bytes.

| Include / entry point | divMMC | Next | AY | Purpose |
|---|---:|---:|---:|---|
| `divmmc_write.inc` / `uart_write` | `12 B` | — | — | A-input register-preserving wrapper over `uart_write_fast` |
| `divmmc_tx_fail.inc` / `uart_tx_fail` | `7 B` | — | — | Default `uart_tx_failed = 1` latch |
| `divmmc_try_write_fast.inc` / `uart_try_write_fast` | `25 B` | — | — | Non-blocking single-sample TX + pending-RX hint |
| `<backend>_ready.inc` / `uart_ready` | `12 B` | `19 B` | `11 B` | Non-destructive RX availability check |
| `<backend>_flush.inc` / `uart_flush` | `12 B` | `51 B` | `36 B` | Full input flush + RX error recovery |
| `<backend>_read_block.inc` / `uart_read_block` | `66 B` | `57 B` | `11 B` | Bounded block RX |
| `send.inc` (`send_string` `10 B` + `send_block` `14 B`) | `24 B` | `24 B` | `24 B` | Portable string and block TX |
| `ring256.inc` + `ring256_vars.inc` | `113 B + 3 B` | `113 B + 3 B` | `113 B + 3 B` | 255-byte non-blocking ring; each routine is also a leaf: `ring256_init.inc` `11 B`, `_used` `9 B`, `_free` `10 B`, `_push` `20 B`, `_pop` `17 B`, `_drain` `46 B` |
| `ring256_read.inc` / `uart_ring_read` | `42 B` | `42 B` | `42 B` | Copies up to `B` queued bytes out of the ring in one call (`21 T/byte`) |
| `next_ring256_fast.inc` / `uart_ring_drain_fast` | — | `55 B` | — | Fast contiguous-span FIFO-to-ring drain |
| `next_dma_block.inc` / `uart_dma_read_block` | — | `88 B` | — | `zxnDMA` RX bursts (`384 B` when `RX_NEAR_FULL`; RX-only) |
| `next_im2_ring.inc` / `uart_im2_*` | — | `71 B` | — | Hardware IM2 UART0 RX ring ISR with Early-RETI (`core >= 3.02.00`) |
| `next_read_block_now.inc` / `uart_read_block_now` | — | `30 B` | — | Drains up to `B` bytes, returns on first empty FIFO |
| `next_read_near_full.inc` / `uart_read_near_full` | — | `34 B` | — | CPU-only burst (`<= 256 B` when `RX_NEAR_FULL`, `34 T/byte` model, no `DI`/`0x6B`) |
| `next_write_block.inc` / `uart_write_block_fast` | — | `80 B` | — | Fast CPU block TX ([`117 T`](docs/design.md#block-and-ring-costs) per ready pair, before Next wait states) |
| `next_try_write.inc` / `uart_try_write` | — | `32 B` | — | Non-blocking single TX probe |
| `next_flush_budget.inc` / `uart_flush_budget` | — | `51 B` | — | Sample-budgeted recovery flush |
| `next_tx_idle.inc` / `uart_tx_idle` | — | `18 B` | — | Queries TX shift-register completion |
| `next_reset.inc` / `uart_esp_reset_*` | — | `23 B` | — | IFF-preserving ESP reset assert/release |
| `next_esp_reset.inc` | — | `31 B` | — | Legacy frame-wait ESP reset |
| `next_flow.inc` / `uart_flow_enable`, `_disable` | — | `32 B` | — | Hardware RTS/CTS toggle (after board/core check) |
| `next_baud_khz.inc` | — | `32 B` | — | Effective ESP `AT+UART_CUR` rates indexed by `NextReg 0x11 & 7` |
| `next_baud_*.inc` (`9600`/`19200`/`38400`/`57600`/`230400`/`460800`/`576000`/`921600`/`1152000`/`2000000`) | — | `16 B` each | — | Optional baud divisor tables (`115200` is in `next_core.inc`) |
| `ay_init_keep_mixer.inc` / `uart_init_keep_mixer` | — | — | `43 B` | Keeps AY tone/noise bits intact |
| `ay_speed.inc` / `uart_esp_set_9600` | — | — | `87 B` | Persistently sets ESP flash baud to `9600,8,1,0,2` (`6.4 ms` with interrupts off) |

| Configuration total (code + state) | divMMC | Next | AY |
|---|---:|---:|---:|
| Minimal compatible duplex core | `77 + 1 B` | `192 + 3 B` | `332 + 3 B` |
| divMMC core without blocking writer (`divmmc_core_try.inc` + `divmmc_try_write_fast.inc`) | `59 + 1 B` | — | — |
| Next core without blocking writer (`next_core_try.inc` + `next_try_write.inc`) | — | `175 + 3 B` | — |
| Compatible full include (`<backend>.inc`) | `167 + 1 B` | `350 + 3 B` | `433 + 3 B` |
| Full + `send.inc` + all optional leaves/tables/speed, without ring, DMA or IM2 | `216 + 1 B` | `843 + 3 B` | `544 + 3 B` |
| The same with the ring leaves, DMA and IM2 (plus the `256 B` buffer) | `371 + 4 B` | `1212 + 6 B` | `699 + 6 B` |

### Backend contracts and limits

- **Source portability:** `src/` uses only shared `sjasmplus` and `z88dk-z80asm` syntax (no local labels, macros, sections, or `#` hex); only the `*_auto.inc` selectors are `sjasmplus`-specific (`IFUSED`). No routine uses `IX` or `IY`; only AY uses `EXX`/`AF'`.
- **divMMC / ZX-Uno:** 1-byte RX buffer; ESP **must** have CTS enabled (`AT+UART_CUR=115200,8,1,0,2`). ISRs touching `#FC3B` must restore the previous index.
- **ZX Spectrum Next:** RX framing/overflow errors halt `uart_read` until `uart_flush`/`uart_flush_budget` succeeds (`2048` quiet empty samples). `uart_write_block` does not service RX while sending — follow [docs/integration.md#simultaneous-next-rx-and-tx](docs/integration.md#simultaneous-next-rx-and-tx) or negotiate RTS/CTS ([examples/next_flow_uart.inc](examples/next_flow_uart.inc)).
- **Next hardware constraints (`core 3.02.04` verified):**
  - **No `zxnDMA` TX:** DMA writes to port `0x133B` re-transmit stale TX FIFO BRAM contents; always use `uart_write_block_fast` (or `uart_write`).
  - **Hardware IM2 Early-RETI:** `next_im2_ring.inc` calls `RETI` (`uart_im2_early_reti`) under `DI` before draining so `im2_int_req` clears without a 2 Mbaud blind window. Because Early-RETI releases `o_dma_int` for any `NextReg 0xCE`-interruptible `zxnDMA` copy (including mem-to-mem), bound DMA bursts to the RX FIFO margin without flow control and never mix UART0 IM2 with UART0 DMA. Under `DI`, enable `NextReg 0xC6` *before* draining residual FIFO bytes, then check both `CF=1` (ring full) and `uart_rx_errors != 0` before retrying.
- **AY-3-8912:** runs with interrupts disabled and returns with `EI`. Put code and stack in uncontended RAM.

---

## Troubleshooting

- **Reads stall permanently after burst traffic on Next:** an RX overflow or framing error is latched in `uart_rx_errors`. Call `uart_flush` or `uart_flush_budget` (or `uart_init`) — `uart_read` intentionally blocks damaged streams until cleared.
- **DMA TX sends garbage or repeats previous packets on Next:** real `3.02.04` silicon limitation on `zxnDMA -> 0x133B`. Replace DMA TX with `uart_write_block_fast` or `uart_write`.
- **Hardware IM2 stops firing after the first packet or hangs on re-arm:** ensure `NextReg 0xC6` is enabled *before* draining residual FIFO bytes, never replace `uart_im2_early_reti`, and check both `uart_rx_errors != 0` (mask RX and run `uart_flush`) and ring-full `CF=1` when re-arming.
- **TX appears ready or garbage bytes arrive on 48K Classic (`divMMC`):** an unattached `#FC3B`/`#FD3B` bus floats screen/attribute bytes. Bound startup waits and require a complete reply line (`OK\r\n`).
- **Corrupted 9600-baud frames on AY:** ensure interrupts were not holding off reads, stack/code are in uncontended memory, and the ESP has already been configured for `9600,8,1,0,2` (note `uart_esp_set_9600` writes ESP flash persistently).

---

## Testing and hardware verification

Run the full automated suite (`sjasmplus`, `z88dk-z80asm`, and Python `z80==1.2.0` required; `zcc` for C bindings):

```sh
python -m unittest discover tests
```

Hardware verification reports and probes:
- [divMMC hardware A/B comparison](docs/divmmc-ab.md) (`48` vs `95` frames at `3.5 MHz`). [Status polling, 3 December](docs/divmmc-ab.md#status-polling-comparison-2026-12-03) (`48`/`48`). [Compact and fast loops](docs/divmmc-ab.md#fast-duplex-on-divtiesus-2026-12-12) (`8.301` → `9.654 kB/s` per direction).
- [Next telemetry probe](docs/next-probe.md) and [one-launch Next battery](docs/next-batch.md) (`44/44` cases + `5 min` duplex soak at `115200` and `2 Mbaud`).
- [CHANGELOG.md](CHANGELOG.md) for revision-by-revision measurements, including Phase 2/3 Next `3.02.04` runs (`80.0 KiB/s` `ring256`, `zxnDMA` RX, Early-RETI IM2 `3/3`).

---

## Repository layout and origins

| Path | Role |
|---|---|
| `src/` | Z80 driver cores, optional leaves, self-sizing `*_auto.inc` includes, baud tables, and `*_vars.inc` state files |
| [bindings/z88dk/](bindings/z88dk/README.md) | `uartzx.h`, module lists `uartzx_<backend>.lst` for libraries that link only what is called, and single-object wrappers `uartzx_<backend>.asm` (`sccz80`, `zsdcc`) |
| `examples/` | [classic_uart.inc](examples/classic_uart.inc), [divmmc_duplex.inc](examples/divmmc_duplex.inc), [divmmc_duplex_shared.inc](examples/divmmc_duplex_shared.inc), [next_flow_uart.inc](examples/next_flow_uart.inc), [next_im2_rx.inc](examples/next_im2_rx.inc), [game_frame_loop.inc](examples/game_frame_loop.inc), [receive_once.inc](examples/receive_once.inc), probe sources |
| `docs/` | [design.md](docs/design.md), [integration.md](docs/integration.md), [dependency-integration.md](docs/dependency-integration.md), [baseline-review.md](docs/baseline-review.md), [sources.md](docs/sources.md), [external-comparisons.md](docs/external-comparisons.md), hardware reports |
| `tools/` | `compare_ports.py` (T-state/port regression checker), `next_probe.py` (NEX telemetry runner) |
| `tests/` | Assembler parity, UART models based on HDL, interrupt timing, C bindings, modularity and README checks |
| [CHANGELOG.md](CHANGELOG.md) | Release and unreleased hardware/driver history |

UartZX consolidates the UART drivers from [NetManZX](https://github.com/IgnacioMonge/NetManZX) (derived from Alex Nihirash's [netman-zx](https://github.com/nihirash/netman-zx)), [BridgeZX](https://github.com/IgnacioMonge/BridgeZX), [SpecTalkZX](https://github.com/IgnacioMonge/spectalkzx), [BitStream](https://github.com/IgnacioMonge/BitStream), and NetChessZX, verified against the published HDL of [ZX-Uno](https://github.com/mcleod-ideafix/zxuno_spectrum_core), [divTIESUS](https://github.com/anarsoul/divtiesus_maple), and [ZX Spectrum Next](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA).

---

## License

[MIT](LICENSE): use, modify, and ship in commercial or open-source projects while keeping the copyright notice.

One exception to check before relying on that: the timed receive code in `src/ay_core.inc` comes from [netman-zx](https://github.com/nihirash/netman-zx) by Alex Nihirash, through NetManZX. Its loops that wait for a start bit, confirm it, and wait for a second byte remain largely unchanged, and the send/sample loops rewritten on 2026-11-22 preserve its exact T-state timing and remain derived from it. `netman-zx` publishes no licence file (checked 2026-11-16 at commit `9cd6173`), and no licence or permission from its author for that code is recorded in this repository.
