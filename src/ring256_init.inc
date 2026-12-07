; uart_ring_init and uart_ring_clear of the 256-byte RX ring.
; Contract: ring256.inc. State: ring256_vars.inc.

uart_ring_init:
    ld (uart_ring_page), a
uart_ring_clear:
    xor a
    ld (uart_ring_head), a
    ld (uart_ring_tail), a
    ret
