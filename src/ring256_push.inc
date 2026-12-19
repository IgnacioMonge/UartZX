; uart_ring_push of the 256-byte RX ring. Contract: ring256.inc.

uart_ring_push:
    ld b, a
    ld hl, (uart_ring_head)     ; L = head, H = tail
    ld a, l
    inc a
    cp h
    ret z                       ; full, CP cleared CF
    ld a, (uart_ring_page)
    ld h, a                     ; HL = (page << 8) | old_head
    ld (hl), b                  ; write payload before advancing head
    inc l
    ld a, l
    ld (uart_ring_head), a
    scf
    ret
