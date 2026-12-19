; Next UART: faster block send. Optional; include it after next.inc. It
; does not replace uart_write_block from send.inc.
;
;   uart_write_block_fast  HL = data, BC = length. The contract of
;                    uart_write_block: CF=0 all sent, BC = 0; CF=1 a byte was
;                    not sent, HL at that byte and BC = bytes left. It makes
;                    the same checks: every byte follows a not-full status
;                    read that keeps the receive errors, a full FIFO gets the
;                    wait of uart_write, and a failed write stops it. Also
;                    destroys DE. When TX has room, 60 T per byte plus 14 T
;                    per span of up to 256 and 88 T setup/return, without the
;                    wait states a Next adds at 28 MHz. The generic loop in
;                    send.inc takes 183 T/byte. Neither loop services RX.

uart_write_block_fast:
    ld a, b
    or c
    ret z                       ; nothing to send: CF=0, as uart_write_block
    ld a, (uart_tx_failed)
    add a, 0xFF                 ; CF=1 after a failed write: send nothing
    ret c
    ld e, c                     ; first span, 0 means 256 bytes
    dec bc
    ld d, b
    inc d                       ; ceil(length / 256), 0 means 256 spans
    ld bc, UART_TX
uart_write_block_fast_byte:
    in a, (c)
    and UART_ERROR_MASK + UART_TX_FULL
    jr nz, uart_write_block_fast_status
uart_write_block_fast_send:
    inc b                       ; OUTI decrements B before addressing UART_TX
    outi                        ; send (HL), advance HL, restore BC = UART_TX
uart_write_block_fast_sent:
    dec e
    jp nz, uart_write_block_fast_byte
    dec d
    jp nz, uart_write_block_fast_byte
    xor a                       ; OUTI does not guarantee CF=0
uart_write_block_fast_done:
    ld b, d
    ld c, e
    ret
uart_write_block_fast_status:
    cp UART_TX_FULL
    call nz, uart_latch_rx_error
    and UART_TX_FULL
    jr z, uart_write_block_fast_send
    ld a, (hl)
    call uart_write             ; waits for room, or fails and latches
    jr c, uart_write_block_fast_failed
    inc hl                      ; scalar uart_write preserves HL
    jr uart_write_block_fast_sent
uart_write_block_fast_failed:
    dec d                       ; restore exact bytes left, preserving CF
    dec e
    inc de
    jr uart_write_block_fast_done
