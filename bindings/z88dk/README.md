# z88dk C bindings (`uartzx.h`)

Thin Z80 assembly ABI wrappers around `src/` for **divMMC / ZX-Uno** and
**ZX Spectrum Next**, verified with `sccz80` (`-clib=new`), `zsdcc`
(`-clib=sdcc_iy` and `-clib=sdcc_ix`). All driver logic stays in Z80 assembly.

## Building

Include `uartzx.h` in your C sources and compile+link **one** backend `.asm`
file with `-I` pointing to `bindings/z88dk` and `-Ca-I` pointing to both
`src` and `bindings/z88dk`:

```sh
# ZX Spectrum Next (zsdcc, IY-free)
zcc +zxn -vn -clib=sdcc_iy -IUartZX/bindings/z88dk -Ca-IUartZX/src -Ca-IUartZX/bindings/z88dk \
    main.c UartZX/bindings/z88dk/uartzx_next.asm -o app -create-app

# ZX Spectrum Next (sccz80)
zcc +zxn -vn -clib=new -IUartZX/bindings/z88dk -Ca-IUartZX/src -Ca-IUartZX/bindings/z88dk \
    main.c UartZX/bindings/z88dk/uartzx_next.asm -o app -create-app

# Classic Spectrum with divMMC / ZX-Uno (zsdcc_iy, zsdcc_ix, or new)
zcc +zx -vn -clib=sdcc_iy -IUartZX/bindings/z88dk -Ca-IUartZX/src -Ca-IUartZX/bindings/z88dk \
    main.c UartZX/bindings/z88dk/uartzx_divmmc.asm -o app -create-app
```

If you need a smaller binary on Next, copy `uartzx_next.asm` into your
project and delete the optional `next_*.inc` and `next_baud_*.inc` lines you do
not call.

## Contracts

- **ABI compatibility:** single-argument functions use `__z88dk_fastcall`;
  two-argument functions use `__smallc __z88dk_callee` with 16-bit parameters,
  producing an identical stack layout on `sccz80`, `zsdcc_iy`, and `zsdcc_ix`.
  `IX` and `IY` are always preserved.
- **`uartzx_read()` / `uartzx_read_raw()`:** return `0..255` when a byte is
  received, or `UARTZX_NO_BYTE` (`-1`) when empty or gated by an RX error.
- **`uartzx_write()` / `uartzx_write_string()` / `uartzx_flush()` / `uartzx_flush_budget()`:**
  return `0` on success, `1` on failure/timeout.
- **`uartzx_try_write()`:** returns `UARTZX_TX_OK` (`0`), `UARTZX_TX_BUSY` (`1`),
  `UARTZX_TX_FAILED` (`2`), or on divMMC `UARTZX_TX_BUSY_RX` (`0x81`, meaning TX
  is busy and an RX byte is held ready for `uartzx_read()`).
- **`uartzx_read_block(buf, room)` / `uartzx_read_block_now(buf, room)`:**
  return the exact number of bytes stored (`0..256`). `room == 0` returns `0`
  without touching the buffer; `room > 256` is clamped to `256` per call.
- **`uartzx_write_block(buf, len)`:** returns the exact number of bytes
  accepted (`0..len`). On Next this uses `uart_write_block_fast`.
- **Next baud tables:** pass `uartzx_baud_9600`, `uartzx_baud_57600`,
  `uartzx_baud_115200`, `uartzx_baud_230400`, `uartzx_baud_1152000`, or
  `uartzx_baud_2000000` to `uartzx_set_baud()`. Use `uartzx_baud_khz_1152000` /
  `uartzx_baud_khz_2000000` indexed by `NextReg 0x11 & 7` when configuring
  the ESP's `AT+UART_CUR` rate.
- **256-byte RX ring (`uartzx_ring_*`):** pass a 256-byte-aligned buffer
  (`((uint16_t)buf & 0xFFu) == 0`, capacity 255 bytes). Portable C alignment:
  `static uint8_t raw[512]; uint8_t *ring = (uint8_t *)(((uint16_t)raw + 255u) & 0xFF00u);`.
  `uartzx_ring_drain(max_bytes)` drains up to `min(max_bytes, free)` bytes
  without blocking (Next uses `uart_ring_drain_fast`; divMMC uses `uart_ring_drain`).
- **Next `zxnDMA` RX bursts (`uartzx_dma_read_block`):** transfers up to
  `384` RX bytes when `RX_NEAR_FULL` is set and no DMA audio/sprite user is
  active (hardware-verified on Next core `3.02.04`). Returns `0` below `384` B
  so the caller falls back to `uartzx_read_block_now()`. Use
  `uartzx_write_block()` for TX (`zxnDMA -> 0x133B` re-sends stale FIFO BRAM
  contents on real Next `3.02.04` silicon).
- **Next Hardware IM2 (`uartzx_im2_enable`, `uartzx_im2_disable`,
  `uartzx_im2_rx_isr`):** core >= 3.02.00 UART0 RX vector helper draining into
  the 256-byte ring (`uartzx_ring_init()` must run first; caller sets up
  `NextReg 0xC0` and installs `uartzx_im2_rx_isr` at vector slot 1).
  `uartzx_im2_rx_isr` executes Early-RETI (`di; call uart_im2_early_reti`
  before draining, exiting via `ei; ret`) to eliminate the FPGA
  `im2_peripheral.vhd` rising-edge blind window at 2 Mbaud (hardware-verified
  on Next core `3.02.04`: 291 IRQs zero-polling paced + 47.06 KiB/s floods, 0
  errors). Under `DI`, enable `NextReg 0xC6` *before* draining residual FIFO
  bytes, then check both ring full (`uartzx_ring_free() == 0`, calling
  `uartzx_im2_disable()` if full) and `uartzx_rx_errors() != 0` (drain can
  stop with bytes still in the FIFO and `0` returned on error — mask RX via
  `uartzx_im2_disable()` and recover via `uartzx_flush()` /
  `uartzx_flush_budget()` before re-arming). Early-RETI releases `o_dma_int` for
  **any** `zxnDMA` transfer interrupted via `NextReg 0xCE` (including
  memory-to-memory copies): without RTS/CTS flow control, bound DMA bursts to
  the RX FIFO margin, and never mix UART0 IM2 with UART0 DMA simultaneously.
