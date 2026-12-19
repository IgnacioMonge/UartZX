; Optional fast Next RX ring drain (~64 T/byte via uart_read_block_now).
; Include after next_core.inc and next_read_block_now.inc.
; Requires ring256_vars.inc and next_vars.inc.
;
;   uart_ring_drain_fast  B = max bytes (0 = none, 1..255). Reads up to
;                         min(B, free) bytes across up to two contiguous page
;                         spans, returning immediately on empty FIFO or RX
;                         error. Out: A = bytes stored (0..255), CF=1 if ring
;                         is full. Destroys BC, DE, HL; preserves IX, IY, IFF.

uart_ring_drain_fast:
    ld hl, (uart_ring_head)     ; L = head, H = tail
    ld a, h
    sub l
    dec a                       ; free = tail - head - 1, modulo 256
    jr z, uart_ring_df_full
    cp b
    jr c, uart_ring_df_cap
    ld a, b
    or a
    ret z                       ; no budget
uart_ring_df_cap:
    ld b, a
    ld e, l                     ; initial head survives uart_read_block_now
    ld a, (uart_ring_page)
    ld h, a
    ld a, b
    add a, l
    jr nc, uart_ring_df_last
    jr z, uart_ring_df_last     ; exact page end, no second span
    push af                     ; A = bytes across the wrap
    xor a
    sub l
    ld b, a                     ; first span ends at the page boundary
    call uart_read_block_now
    pop bc                      ; B = second span, keep CF from the first
    jr nc, uart_ring_df_done    ; FIFO empty or RX fault
    dec h
uart_ring_df_last:
    call uart_read_block_now
uart_ring_df_done:
    ld a, l
    ld (uart_ring_head), a      ; publish only after the copy
    sub e
    ld b, a                     ; bytes read, including any wrap
    ld a, (uart_ring_tail)
    dec a
    xor l
    sub 1                       ; CF=1 only if head == tail - 1
    ld a, b
    ret
uart_ring_df_full:
    xor a
    scf
    ret
