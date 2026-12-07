; uart_ring_used of the 256-byte RX ring. Contract: ring256.inc.

uart_ring_used:
    ld a, (uart_ring_tail)
    ld b, a
    ld a, (uart_ring_head)
    sub b
    ret
