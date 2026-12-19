; uart_ring_pop of the 256-byte RX ring. Contract: ring256.inc.

uart_ring_pop:
    ld hl, (uart_ring_head)     ; L = head, H = tail
    ld a, l
    cp h
    ret z                       ; empty: CP equal leaves CF=0
    ld l, h                     ; L = tail
    ld a, (uart_ring_page)
    ld h, a                     ; HL = (page << 8) | tail
    ld h, (hl)                  ; read payload before advancing tail
    ld a, l
    inc a
    ld (uart_ring_tail), a
    ld a, h
    scf
    ret
