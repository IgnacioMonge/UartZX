; uart_ring_free of the 256-byte RX ring. Contract: ring256.inc.

uart_ring_free:
    ld a, (uart_ring_head)
    inc a
    ld b, a
    ld a, (uart_ring_tail)
    sub b
    ret
