# z88dk C bindings (`uartzx.h`)

Thin Z80 assembly ABI wrappers around `src/` for **divMMC / ZX-Uno**,
**ZX Spectrum Next** and **AY-3-8912**, verified with `sccz80` (`-clib=new`)
and `zsdcc` (`-clib=sdcc_iy`, `-clib=sdcc_ix`). All driver logic stays in Z80
assembly. Pick one backend per program.

## Building: link only what you call

Each backend is a list of small modules (`uartzx_next.lst`,
`uartzx_divmmc.lst`, `uartzx_ay.lst`): one per driver leaf and one per C
function. Closely related functions share a module, such as the three of
`next_esp_reset.asm`. Build the list into a library once, then link it with
`-l`: the linker takes the modules your program references, and what they
need, and nothing else.

```sh
# Once per backend (next, divmmc or ay). -O keeps the objects out of UartZX.
z88dk-z80asm -IUartZX/src -IUartZX/bindings/z88dk -Obuild/uartzx \
    -xbuild/uartzx_next.lib @UartZX/bindings/z88dk/uartzx_next.lst

# ZX Spectrum Next (zsdcc; use -clib=new for sccz80)
zcc +zxn -vn -clib=sdcc_iy -IUartZX/bindings/z88dk main.c -Lbuild -luartzx_next -o app -create-app

# Classic Spectrum with divMMC / ZX-Uno, or with the AY port (-luartzx_ay)
zcc +zx -vn -clib=sdcc_iy -IUartZX/bindings/z88dk main.c -Lbuild -luartzx_divmmc -o app -create-app
```

A program that calls only `uartzx_init`, `uartzx_write` and `uartzx_read`
(`zsdcc`, measured with `-startup=31` against an empty `main`):

| Backend | Library | Whole object | Saved |
|---|---:|---:|---:|
| divMMC / ZX-Uno | `+88 B` | `+557 B` | `469 B` |
| ZX Spectrum Next | `+218 B` | `+1457 B` | `1239 B` |
| AY-3-8912 | `+358 B` | `+872 B` | `514 B` |

The library is plain `z80` code and also serves assembly programs built with
`z88dk-z80asm`: reference `uart_init`, `uart_read`... as `EXTERN` and link
with `-L<dir> -luartzx_<backend>`. The modules place code in `code_user` and
state in `bss_user`.

### Whole object

`uartzx_next.asm`, `uartzx_divmmc.asm` and `uartzx_ay.asm` include every
module of their list in one object, so all of it is linked whatever the
program calls. They keep the build of earlier releases working:

```sh
zcc +zxn -vn -clib=sdcc_iy -IUartZX/bindings/z88dk -Ca-IUartZX/src -Ca-IUartZX/bindings/z88dk \
    main.c UartZX/bindings/z88dk/uartzx_next.asm -o app -create-app
```

## Contracts

- **ABI compatibility:** single-argument functions use `__z88dk_fastcall`;
  two-argument functions use `__smallc __z88dk_callee` with 16-bit parameters,
  producing an identical stack layout on `sccz80`, `zsdcc_iy`, and `zsdcc_ix`.
  `IX` and `IY` are always preserved.
- **`uartzx_read()` / `uartzx_read_raw()`:** return `0..255` when a byte is
  received, or `UARTZX_NO_BYTE` (`-1`) when empty or gated by an RX error.
- **`uartzx_write()` / `uartzx_write_string()` / `uartzx_flush()` / `uartzx_flush_budget()`:**
  return `0` on success, `1` on failure/timeout.
- **`uartzx_rx_errors()`:** the latched `UARTZX_ERR_*` bits; guarded reads report
  nothing until a flush completes. Always `0` on divMMC, whose UART reports no
  receive errors.
- **AY backend:** a write cannot fail (`uartzx_write`, `uartzx_try_write` and
  `uartzx_tx_failed` return `0`); every routine that touches the port returns
  with interrupts enabled, and those that receive or flush use the alternate
  registers; keep code and stack in uncontended memory. `uartzx_ready()` sees only a second byte
  already held, so `while (!uartzx_ready());` never ends: poll with
  `uartzx_read()`. `uartzx_init_keep_mixer()` and `uartzx_esp_set_9600()`
  exist only here.
- **`uartzx_try_write()`:** returns `UARTZX_TX_OK` (`0`), `UARTZX_TX_BUSY` (`1`),
  `UARTZX_TX_FAILED` (`2`), or on divMMC `UARTZX_TX_BUSY_RX` (`0x81`, meaning TX
  is busy and an RX byte is held ready for `uartzx_read()`).
- **`uartzx_read_block(buf, room)` / `uartzx_read_block_now(buf, room)`:**
  return the exact number of bytes stored (`0..256`). `room == 0` returns `0`
  without touching the buffer; `room > 256` is clamped to `256` per call.
- **`uartzx_write_block(buf, len)`:** returns the exact number of bytes
  accepted (`0..len`). On Next this uses `uart_write_block_fast`.
- **Next baud tables:** pass `uartzx_baud_9600`, `uartzx_baud_19200`,
  `uartzx_baud_38400`, `uartzx_baud_57600`, `uartzx_baud_115200`,
  `uartzx_baud_230400`, `uartzx_baud_460800`, `uartzx_baud_576000`,
  `uartzx_baud_921600`, `uartzx_baud_1152000`, or `uartzx_baud_2000000` to
  `uartzx_set_baud()`. After `uartzx_init()`, this call uses the saved video
  timing without masking interrupts or accessing NextRegs. The library
  provides the extra byte of state and links only the tables named by the
  program. If you already have the timing index (`NextReg 0x11 & 7`), you
  can pass a single entry to `uartzx_set_divisor(&uartzx_baud_2000000[timing])`.
  Use that index with `uartzx_baud_khz_1152000` or `uartzx_baud_khz_2000000`
  for the ESP's `AT+UART_CUR` rate. Keep the table mapped and the UART
  under exclusive control. See [rate changes](../../docs/integration.md#next-tx-completion-and-effective-fast-rates).
- **Next `uartzx_esp_reset()`** resets both the ESP and the expansion bus.
  It waits for 25 interrupts using `HALT`. Enable interrupts and leave only
  the video frame interrupt active for a hold of about 25 frames. Other
  interrupt sources shorten the hold. The default `+zxn` startup leaves
  interrupts disabled. Call `intrinsic_ei()` first or the wait can hang
  with reset asserted. If other interrupts must stay active, time the pulse
  yourself with [`uartzx_esp_reset_assert()` and `uartzx_esp_reset_release()`](../../docs/integration.md#reset-waits-and-overlays).
- **256-byte RX ring (`uartzx_ring_*`):** pass a 256-byte-aligned buffer
  (`((uint16_t)buf & 0xFFu) == 0`, capacity 255 bytes). Portable C alignment:
  `static uint8_t raw[512]; uint8_t *ring = (uint8_t *)(((uint16_t)raw + 255u) & 0xFF00u);`.
  `uartzx_ring_drain(max_bytes)` drains up to `min(max_bytes, free)` bytes.
  Next (`uart_ring_drain_fast`) and divMMC (`uart_ring_drain`) return without
  waiting for more; on divMMC a call usually stores one byte. AY
  (`uart_ring_drain`) listens for each byte for up to about 3.9 ms with
  interrupts off, and stops when none arrives.
  `uartzx_ring_read(buf, room)` copies up to `min(room, 255)` queued bytes in
  one call (`21 T` per byte plus setup) and returns the count.
- **Next `zxnDMA` RX bursts (`uartzx_dma_read_block`):** transfers up to
  `384` RX bytes when `RX_NEAR_FULL` is set. The caller must make sure that
  no DMA audio/sprite user is active: the routine cannot see one. (The 1.0.0
  code was hardware-verified on Next core `3.02.04`; the current one has only
  run in the model.) Returns `0` below `384` B so the
  caller falls back to `uartzx_read_block_now()`. Use
  `uartzx_write_block()` for TX (`zxnDMA -> 0x133B` re-sends stale FIFO BRAM
  contents on real Next `3.02.04` silicon).
- **Next Hardware IM2 (`uartzx_im2_enable`, `uartzx_im2_disable`,
  `uartzx_im2_rx_isr`):** core >= 3.02.00 UART0 RX vector helper draining into
  the 256-byte ring (`uartzx_ring_init()` must run first; caller sets up
  `NextReg 0xC0` and installs `uartzx_im2_rx_isr` at vector slot 1).
  With RX armed, only the ISR drains the FIFO. Consume via `uartzx_ring_read()`
  or `uartzx_ring_pop()`. Check for a masked source after each batch.
  Even with an empty ring, periodically call `uartzx_ready()` under DI,
  then inspect `uartzx_rx_errors()`. A framing error alone produces no
  RX-available interrupt. Leave pending bytes to the ISR.
  Serialize TX status reads with the ISR using short `uartzx_try_write()`
  attempts, as both paths may update the RX error latch.
  `uartzx_im2_rx_isr` executes Early-RETI (`di; call uart_im2_early_reti`
  before draining, exiting via `ei; ret`) to eliminate the FPGA
  `im2_peripheral.vhd` rising-edge blind window at 2 Mbaud (1.0.0 code
  hardware-verified on Next core `3.02.04`: 291 IRQs zero-polling paced +
  47.06 KiB/s floods, 0 errors; the current one has only run in the model).
  Under `DI`, enable `NextReg 0xC6` *before* draining residual FIFO bytes,
  then check both ring full (`uartzx_ring_free() == 0`, calling
  `uartzx_im2_disable()` if full) and `uartzx_rx_errors() != 0` (drain can
  stop with bytes still in the FIFO and `0` returned on error — mask RX via
  `uartzx_im2_disable()` and recover via `uartzx_flush()` /
  `uartzx_flush_budget()` before re-arming). Early-RETI releases `o_dma_int` for
  **any** `zxnDMA` transfer interrupted via `NextReg 0xCE` (including
  memory-to-memory copies): without RTS/CTS flow control, bound DMA bursts to
  the RX FIFO margin, and never mix UART0 IM2 with UART0 DMA simultaneously.
  `uartzx_im2_disable()` does not cancel a request already latched: after a
  call under `DI` the ISR can still run once when interrupts return. Before
  polling RX or reusing the buffer, enable interrupts and empty the ring.
