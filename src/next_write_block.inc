; Next UART: optional block send after next_core.inc or next.inc.
; As uart_write_block in send.inc: HL = data, BC = length. On success
; CF=0 and BC=0. On failure CF=1 with HL and BC at the unsent suffix.
; Destroys AF and DE. Every OUT follows a fresh status sample. A full
; FIFO uses uart_write for the bounded wait. TX never consumes RX.

uart_write_block_fast:
    ld a, b
    or c
    ret z                       ; zero length, even after a failed write
    ld a, (uart_tx_failed)
    or a
    jr nz, uart_write_block_fast_latched
    ld e, c                     ; low span first, 0 means 256 bytes
    dec bc
    ld d, b                     ; number of whole spans still to follow
    ld bc, UART_TX
uart_write_block_fast_byte:
    in a, (c)
    and UART_ERROR_MASK + UART_TX_FULL
    jr nz, uart_write_block_fast_status
uart_write_block_fast_send:
    inc b                       ; OUTI decrements B before addressing UART_TX
    outi
uart_write_block_fast_sent:
    dec e
    jp nz, uart_write_block_fast_pair
uart_write_block_fast_done:
    ld b, d
    ld c, e
    or d                        ; A=0 on success, OUTI leaves carry undefined
    ret z                       ; no later spans, BC=0
    dec d
    ld bc, UART_TX
uart_write_block_fast_pair:
    in a, (c)
    and UART_ERROR_MASK + UART_TX_FULL
    jr nz, uart_write_block_fast_status
    inc b
    outi
    dec e
    jr z, uart_write_block_fast_done
    in a, (c)
    and UART_ERROR_MASK + UART_TX_FULL
    jr nz, uart_write_block_fast_status
    inc b
    outi
    dec e
    jp nz, uart_write_block_fast_pair
    jp uart_write_block_fast_done
uart_write_block_fast_status:
    cp UART_TX_FULL
    jp z, uart_write_block_fast_wait
    call uart_latch_rx_error
    and UART_TX_FULL
    jr z, uart_write_block_fast_send
uart_write_block_fast_wait:
    ld a, (hl)
    call uart_write             ; bounded wait with the standard failure latch
    jr c, uart_write_block_fast_failed
    inc hl
    xor a
    jp uart_write_block_fast_sent
uart_write_block_fast_failed:
    ld b, d
    ld c, e
    dec c                       ; E=0 represents 256 pending bytes
    inc bc
uart_write_block_fast_latched:
    scf
    ret
