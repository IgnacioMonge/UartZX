; Next UART: optional block send after next_core.inc or next.inc.
; As uart_write_block in send.inc: HL = data, BC = length. On success
; CF=0 and BC=0. On failure CF=1 with HL and BC at the unsent suffix.
; Destroys AF and DE. Every OUT follows a fresh status sample. A full
; FIFO uses uart_write for the bounded wait. TX never consumes RX.

uart_write_block_fast:
    ld a, (uart_tx_failed)
    or a
    jr nz, uart_write_block_fast_latched
    ; Start with C bytes (zero means 256), then D whole spans.
    cp c                        ; A=0, carry iff C is nonzero
    dec a                       ; #FF, keep carry
    adc a, b                    ; B - (C == 0), carry iff BC is nonzero
    ret nc                      ; no output for zero length
    ld d, a
    ld e, c
uart_write_block_fast_span:
    ld bc, UART_TX
uart_write_block_fast_byte:
    in a, (c)
    and UART_ERROR_MASK + UART_TX_FULL
    jr nz, uart_write_block_fast_status
uart_write_block_fast_send:
    inc b                       ; OUTI decrements B before addressing UART_TX
    outi
    dec e
    jr z, uart_write_block_fast_done
    in a, (c)
    and UART_ERROR_MASK + UART_TX_FULL
    jr nz, uart_write_block_fast_status
    inc b
    outi
    dec e
    jp nz, uart_write_block_fast_byte
uart_write_block_fast_done:
    ld b, d
    ld c, e
    or d                        ; A=0 here, clear the carry left by OUTI
    ret z
    dec d
    jp uart_write_block_fast_span
uart_write_block_fast_status:
    cp UART_TX_FULL
    jr z, uart_write_block_fast_wait
    call uart_latch_rx_error
    and b                       ; #13 retains only TX_FULL from the masked status
    jr z, uart_write_block_fast_send
uart_write_block_fast_wait:
    ld a, (hl)
    call uart_write             ; bounded wait with the standard failure latch
    jr c, uart_write_block_fast_failed
    inc hl
    dec e
    jr nz, uart_write_block_fast_byte
    xor a
    jr uart_write_block_fast_done
uart_write_block_fast_failed:
    ld b, d
    ld c, e
    dec c                       ; E=0 represents 256 pending bytes
    inc bc
uart_write_block_fast_latched:
    ld a, b                     ; an empty send succeeds even after failure
    or c
    ret z
    scf
    ret
