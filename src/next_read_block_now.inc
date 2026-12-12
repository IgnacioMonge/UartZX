; Optional Next RX drain. Include after next_core.inc or next.inc.
; HL = destination, B = room (1..255, 0 = 256). Return on the first empty
; status sample, a latched/new RX error, or a full buffer. HL points past
; the bytes stored, D is the remaining room, and CF=1 only if full.
; Clobbers AF and BC. Preserves E and interrupt state. No additional state.

uart_read_block_now:
    ld d, b
    ld a, (uart_rx_errors)
    or a
    ret nz                      ; CF=0, leave the FIFO untouched
    ld bc, UART_TX
uart_read_block_now_poll:
    in a, (c)
    and UART_ERROR_MASK + UART_RX_READY
    dec a                       ; only a clean, ready sample equals 1
    jr nz, uart_read_block_now_stop
    inc b                       ; UART_RX
    ini                         ; store, advance HL, return B to UART_TX
    dec d
    jp nz, uart_read_block_now_poll ; 64 T/byte while data is queued
    scf
    ret
uart_read_block_now_stop:
    inc a                       ; recover the sampled bits, CF still clear
    ret z                       ; empty, CF=0
    jp uart_latch_rx_error
