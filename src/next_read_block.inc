; Optional next uart_read_block; include after next_core.inc.
; No extra state. Contract and constants: next_core.inc.

uart_read_block:
    ld d, b                     ; D = room
    ld a, (uart_rx_errors)
    or a
    ret nz
    ld bc, UART_TX
    in a, (c)
    and UART_ERROR_MASK + UART_RX_READY
    ret z                       ; nothing waiting, CF=0
uart_read_block_ready:
    dec a                       ; only clean RX-ready was 1
    jr nz, uart_read_block_check
uart_read_block_byte:
    inc b                       ; first byte on entry or after a gap
    ini
    dec d
    scf                         ; INI leaves CF undefined
    ret z                       ; no need to prepare the loop for one byte
    ld e, UART_ERROR_MASK + UART_RX_READY
uart_read_block_bulk:
    in a, (c)
    and e
    dec a
    jr nz, uart_read_block_gap
    inc b
    ini                         ; store, advance HL, restore BC = UART_TX
    dec d
    jp nz, uart_read_block_bulk
    scf
    ret
uart_read_block_gap:
    ld e, UART_IDLE_POLLS       ; count this sample as the first idle poll
uart_read_block_check:
    inc a                       ; recover sampled bits, CF still clear from AND
uart_read_block_errors:
    jp nz, uart_latch_rx_error
    dec e
    ret z                       ; idle
    in a, (c)
    and UART_ERROR_MASK + UART_RX_READY
    jr nz, uart_read_block_ready ; reuse the first sample's error check
    jp uart_read_block_errors    ; Z still set, keep the 96-poll window
