; uart_ring_push of the 256-byte RX ring. Contract: ring256.inc.

uart_ring_push:
    push af
    ld hl, (uart_ring_head)     ; L = head, H = tail
    ld a, l
    inc a
    cp h
    jr z, uart_ring_push_full
    ld a, (uart_ring_page)
    ld h, a                     ; HL = (page << 8) | old_head
    pop af
    ld (hl), a                  ; write payload before advancing head
    inc l
    ld a, l
    ld (uart_ring_head), a
    scf
    ret
uart_ring_push_full:
    pop af
    or a                        ; CF=0
    ret
