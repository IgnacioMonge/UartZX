; Optional ay uart_flush; include after ay_core.inc.
; No extra state. Contract and constants: ay_core.inc.

uart_flush:
    ld bc, UART_FLUSH_MAX + 2   ; the extra read tells whether more is coming
uart_flush_clear:
    xor a
    ld (uart_rx_errors), a      ; a damaged byte goes like the others
uart_flush_next:
    dec bc
    ld a, b
    or c
    jr z, uart_flush_gave_up
    push bc
    call uart_read_raw
    pop bc
    jr c, uart_flush_next
    ld a, (uart_rx_errors)
    or a
    jr nz, uart_flush_clear
    ret                         ; the line went quiet: CF=0
uart_flush_gave_up:
    ld (uart_second_avail), a   ; gave up: keep no byte from before
    ld a, UART_RX_RECOVERY
    ld (uart_rx_errors), a      ; only a completed flush or init reopens RX
    scf
    ret
