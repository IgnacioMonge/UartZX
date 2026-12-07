; Optional block read from the 256-byte RX ring: the consumer side of
; uart_ring_pop for many bytes at once. Include after ring256_used.inc (or
; ring256.inc); state in ring256_vars.inc. No extra state.
;
;   uart_ring_read   HL = destination, B = max bytes (0 = none, 1..255).
;                    Copies min(B, queued) bytes in arrival order, across the
;                    page wrap, and frees them. Out: A = bytes copied
;                    (0..255), Z=1 if none, HL = next free position.
;                    Destroys BC, DE. 37 T-states a byte. Like uart_ring_pop
;                    it writes only the tail, once, after the copy: safe
;                    against an interrupt handler that fills the ring.

uart_ring_read:
    ld c, b                     ; C = max bytes
    call uart_ring_used         ; A = queued, destroys B
    cp c
    jr c, uart_ring_read_count  ; fewer queued than asked for
    ld a, c
uart_ring_read_count:
    or a
    ret z                       ; nothing to copy: A = 0, Z=1
    ld b, a
    ld c, a                     ; C = bytes copied, for the return
    ex de, hl                   ; DE = destination
    ld hl, (uart_ring_tail)     ; L = tail, H = page
uart_ring_read_byte:
    ld a, (hl)
    ld (de), a
    inc de
    inc l                       ; wraps inside the page
    djnz uart_ring_read_byte
    ld a, l
    ld (uart_ring_tail), a      ; publish the tail after the copy
    ex de, hl                   ; HL = next free position
    ld a, c
    or a                        ; Z=0
    ret
