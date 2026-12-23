; Optional CPU-only RX_NEAR_FULL burst RX drain for ZX Spectrum Next.
; Include after next_core.inc or next.inc; requires next_vars.inc.
;
; Intended for consumers without hardware flow control (RTS/CTS) or zxnDMA
; (port 0x6B) and with tight code budgets. Uses plain Z80 opcodes only, adds
; 0 B of BSS state, never touches port 0x6B and never disables interrupts.
;
; Single RX / status owner: because this routine never executes DI, the caller
; must guarantee exclusive UART0 RX and status ownership while it executes (do
; not combine with an armed uart_im2_rx_isr, UART0 DMA, or any ISR accessing
; 0x133B/0x143B/0x163B). A concurrent RX drain or FIFO reset between the
; entry RX_NEAR_FULL check and the INI loop can drop occupancy below N so INI
; silently reads 0x00 from an empty FIFO, and a concurrent 0x133B read clears
; sticky hardware error bits (2 and 6) before the post-burst re-sample.
;
; Signature choice (HL = dst, B = room 1..255, 0 = 256): matches
; uart_read_block_now (next_read_block_now.inc). Using LD D, B saves 1 code
; byte and 3 T-states over a fixed 256-byte LD D, 0 while letting callers drain
; bounded spans (<= 256 B, e.g. ring wrap segments or partial frames) below the
; 384-byte RX_NEAR_FULL threshold; pass B = 0 for a full 256-byte burst.
;
;   uart_read_near_full
;     In:  HL = destination, B = room (1..255, 0 = 256).
;     Out: Clean burst completed (N = room bytes):
;            HL = dst + N, D = 0, CF = 1, ZF = 1 (Z), A = 0, uart_rx_errors = 0.
;          Clean refusal (uart_rx_errors == 0 and RX_NEAR_FULL bit 3 clear, < 384 B):
;            HL = dst, D = B, CF = 0, ZF = 1 (Z), A = 0, FIFO untouched (1 status read).
;          Pre-latched error on entry (uart_rx_errors != 0):
;            HL = dst, D = B, CF = 0, ZF = 0 (NZ), A = uart_rx_errors, 0 port I/O.
;          New RX error on entry status (0x04/0x40, alone or with 0x08/0x01):
;            HL = dst, D = B, CF = 0, ZF = 0 (NZ), A = sampled & 0x44,
;            uart_rx_errors updated via uart_latch_rx_error, FIFO untouched.
;          Post-burst error on final 0x133B re-sample after storing N bytes:
;            HL = dst + N, D = 0, CF = 0, ZF = 0 (NZ), A = sampled & 0x44,
;            uart_rx_errors updated via uart_latch_rx_error.
;     Clobbers: AF, BC, D (and HL on burst). Preserves: E, IX, IY, alt regs, IFF.
;     Stack: 0 B internal on clean paths; 4 B via uart_latch_rx_error on error.
;     Size: 34 B code, 0 B extra RAM.
;     Model T-states (plain Z80, excluding caller CALL, including RET, no waits):
;       Burst loop: 34 T/byte (LD/INI/DEC/JP NZ); 256 B clean burst: 8,821 T.
;       N-byte clean burst: 34*N + 117 T; post-burst error: 34*N + 186 T.
;       Clean < 384 B refusal: 66 T; pre-latched error: 32 T; entry error: 179 T.
;       Next core 3.02.03 28 MHz SRAM/Bank-5 read wait states (calculated, +1 T per
;       memory read): 41 T/byte in loop (7 instruction/operand reads). Physical
;       Next hardware validation pending.

uart_read_near_full:
    ld d, b
    ld a, (uart_rx_errors)
    or a
    ret nz                      ; CF=0, NZ: pre-existing error, leave FIFO untouched
    ld bc, UART_TX
    in a, (c)
    and UART_ERROR_MASK + UART_RX_NEAR_FULL
    ret z                       ; CF=0, Z: below 384 B and clean
    cp UART_RX_NEAR_FULL
    jr nz, uart_read_near_full_err ; any error bit (0x04/0x40), alone or with 0x08
uart_read_near_full_loop:
    inc b                       ; UART_RX (0x143B)
    ini                         ; store (HL++), leave B = 0x13 (UART_TX)
    dec d
    jp nz, uart_read_near_full_loop ; 34 T/byte in Z80 model
    in a, (c)                   ; re-sample 0x133B once after burst
uart_read_near_full_err:
    and UART_ERROR_MASK         ; clears CF (e.g. if cp 0x08 set CF on 0x04) & sets Z/NZ
    jp nz, uart_latch_rx_error  ; preserves A, CF=0, NZ; latches bits into uart_rx_errors
    scf                         ; burst completed cleanly: CF=1, Z, A=0
    ret
