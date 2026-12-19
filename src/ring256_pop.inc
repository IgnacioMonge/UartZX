; uart_ring_pop of the 256-byte RX ring. Contract: ring256.inc.

uart_ring_pop:
    ld hl, (uart_ring_tail)     ; L = tail, H = page
    ld a, (uart_ring_head)
    cp l
    ret z                       ; empty: CP equal leaves CF=0
    ld h, (hl)                  ; read payload before advancing tail
    ld a, l
    inc a
    ld (uart_ring_tail), a
    ld a, h
    scf
    ret
