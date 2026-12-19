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
    dec a                       ; only clean RX-ready was 1
    jr nz, uart_read_block_check
uart_read_block_ready:
    ld e, UART_ERROR_MASK + UART_RX_READY
uart_read_block_byte:
    inc b                       ; UART_RX
    ini                         ; store, HL+1, B back to UART_TX
    dec d
    jr z, uart_read_block_full  ; buffer full, CF=1
    in a, (c)
    and e
    dec a
    jp z, uart_read_block_byte  ; queued bytes never reload the idle counter
    ld e, UART_IDLE_POLLS
    jr uart_read_block_check    ; this sample counts toward the idle window
uart_read_block_poll:
    in a, (c)
    and UART_ERROR_MASK + UART_RX_READY
    dec a
    jr z, uart_read_block_ready
uart_read_block_check:
    inc a                       ; recover sampled bits; CF still clear from AND
    jr nz, uart_read_block_error
    dec e
    jr nz, uart_read_block_poll
    ret                         ; idle, CF=0
uart_read_block_full:
    scf                         ; INI leaves CF undefined on real hardware
    ret
uart_read_block_error:
    jp uart_latch_rx_error      ; returns for this routine; CF=0 from AND
