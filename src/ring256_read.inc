; Optional batch read from the 256-byte RX ring. Needs ring256_vars.inc.
; HL = destination, B = max bytes (0 = none, 1..255). Out: A = bytes copied,
; Z=1 if none, HL = next free position. Destroys BC and DE.
; Snapshot the queued count once. Publish the tail only after both spans
; are copied, so an interrupt producer cannot reuse any unread slot.

uart_ring_read:
    ex de, hl                   ; DE = destination
    ld hl, (uart_ring_tail)     ; L = tail, H = page
    ld a, (uart_ring_head)
    sub l
    cp b
    jr c, uart_ring_read_count
    ld a, b
uart_ring_read_count:
    or a
    jr z, uart_ring_read_done
    push af                     ; count and return flags
    ld c, a
    ld b, 0
    add a, l
    jr nc, uart_ring_read_copy
    jr z, uart_ring_read_copy   ; exact page end, no second span
    ld b, a                     ; B = bytes across the wrap
    ld a, c
    sub b
    ld c, a                     ; C = bytes to page end
    ld a, b
    ld b, 0
    ldir
    dec h                       ; return to the ring page with L = 0
    ld c, a
uart_ring_read_copy:
    ldir
    ld a, l
    ld (uart_ring_tail), a
    pop af
uart_ring_read_done:
    ex de, hl
    ret
