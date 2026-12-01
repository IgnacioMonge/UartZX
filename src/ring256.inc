; Optional 256-byte page-aligned SPSC circular RX ring (255-byte capacity).
; Include after any core (<backend>_core.inc or <backend>.inc) and include
; ring256_vars.inc once in writable RAM/BSS.
; Written in the syntax sjasmplus and z88dk-z80asm share: plain Z80 only.
;
;   uart_ring_init   A = high byte of 256-byte aligned buffer (0xXX00..0xXXFF).
;                    Clears head and tail. Destroys A.
;   uart_ring_clear  Clears head and tail, keeping page. Destroys A.
;   uart_ring_used   Out: A = bytes queued (0..255), Z=1 if empty. Destroys B.
;   uart_ring_free   Out: A = free slots (0..255), Z=1 if full. Destroys B.
;   uart_ring_push   A = byte. Out: CF=1 stored, CF=0 full. Destroys A, B, HL.
;   uart_ring_pop    Out: CF=1 and A = byte, or CF=0 empty. Destroys HL.
;   uart_ring_drain  B = max bytes (0 = none, 1..255). Drains via uart_read up
;                    to min(B, free), stopping on empty, error latch or full.
;                    Out: A = bytes stored (0..255), CF=1 if ring is full.
;                    Destroys BC, DE, HL; preserves IX, IY.

uart_ring_init:
    ld (uart_ring_page), a
uart_ring_clear:
    xor a
    ld (uart_ring_head), a
    ld (uart_ring_tail), a
    ret

uart_ring_used:
    ld a, (uart_ring_tail)
    ld b, a
    ld a, (uart_ring_head)
    sub b
    ret

uart_ring_free:
    ld a, (uart_ring_head)
    inc a
    ld b, a
    ld a, (uart_ring_tail)
    sub b
    ret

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

uart_ring_pop:
    ld hl, (uart_ring_head)     ; L = head, H = tail
    ld a, l
    cp h
    ret z                       ; empty: CP equal leaves CF=0
    ld l, h                     ; L = tail
    ld a, (uart_ring_page)
    ld h, a                     ; HL = (page << 8) | tail
    ld a, (hl)                  ; read payload before advancing tail
    push af
    ld a, l
    inc a
    ld (uart_ring_tail), a
    pop af
    scf
    ret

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
