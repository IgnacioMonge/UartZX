; uart_ring_drain of the 256-byte RX ring: needs uart_read from any core and
; uart_ring_free (ring256_free.inc). Contract: ring256.inc.

uart_ring_drain:
    ld c, b                     ; C = max bytes
    call uart_ring_free         ; A = free (0..255), Z=1 if full, destroys B
    jr z, uart_ring_drain_full
    inc c
    dec c
    jr z, uart_ring_drain_zero
    cp c
    jr c, uart_ring_drain_cap
    ld a, c
uart_ring_drain_cap:
    ld c, a                     ; C = limit (1..255)
    ld b, 0                     ; B = bytes stored
uart_ring_drain_loop:
    push bc
    call uart_read              ; preserves DE, HL
    pop bc
    jr nc, uart_ring_drain_done
    ld hl, (uart_ring_head)     ; L = head
    ld d, a                     ; byte in D
    ld a, (uart_ring_page)
    ld h, a                     ; HL = (page << 8) | head
    ld (hl), d                  ; store byte before publishing head
    inc l
    ld a, l
    ld (uart_ring_head), a
    inc b
    dec c
    jr nz, uart_ring_drain_loop
uart_ring_drain_done:
    ld d, b                     ; save stored count
    call uart_ring_free         ; Z=1 if full
    ld a, d
    jr z, uart_ring_drain_ret_full
    or a                        ; CF=0
    ret
uart_ring_drain_ret_full:
    scf
    ret
uart_ring_drain_full:
    xor a
    scf
    ret
uart_ring_drain_zero:
    xor a
    ret
