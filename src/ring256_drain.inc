; uart_ring_drain of the 256-byte RX ring. Needs uart_read from any core
; and ring256_vars.inc. Contract: ring256.inc.

uart_ring_drain:
    ld hl, (uart_ring_head)     ; L = head, H = tail
    ld a, h
    sub l
    dec a                       ; free = tail - head - 1, modulo 256
    jr z, uart_ring_drain_full
    cp b
    jr c, uart_ring_drain_cap
    ld a, b
    or a
    ret z                       ; no budget
uart_ring_drain_cap:
    ld e, a                     ; E = remaining capacity
    ld d, 0                     ; D = bytes stored
    ld a, (uart_ring_page)
    ld h, a
uart_ring_drain_loop:
    call uart_read              ; all backends preserve DE and HL
    jr nc, uart_ring_drain_done
    ld (hl), a                  ; store byte before publishing head
    inc l
    ld a, l
    ld (uart_ring_head), a
    inc d
    dec e
    jp nz, uart_ring_drain_loop
uart_ring_drain_done:
    ld a, (uart_ring_tail)      ; a concurrent consumer may have freed space
    dec a
    xor l
    sub 1                       ; CF=1 only if head == tail - 1
    ld a, d
    ret
uart_ring_drain_full:
    xor a
    scf
    ret
