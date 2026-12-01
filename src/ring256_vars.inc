; Optional 256-byte circular RX ring: state. Include once in RAM/BSS.
; Zero-initialised; call uart_ring_init before using the ring.
; Keep these three bytes adjacent in this order.
uart_ring_head:
    defb 0
uart_ring_tail:
    defb 0
uart_ring_page:
    defb 0
