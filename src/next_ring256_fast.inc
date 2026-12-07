; Optional fast Next RX ring drain (~66 T/byte via uart_read_block_now).
; Include after next_core.inc, next_read_block_now.inc and ring256.inc, or in
; place of the whole ring256.inc the one leaf called here: ring256_free.inc.
; Requires ring256_vars.inc and next_vars.inc.
;
;   uart_ring_drain_fast  B = max bytes (0 = none, 1..255). Reads up to
;                         min(B, free) bytes across up to two contiguous page
;                         spans, returning immediately on empty FIFO or RX
;                         error. Out: A = bytes stored (0..255), CF=1 if ring
;                         is full. Destroys BC, DE, HL; preserves IX, IY, IFF.

uart_ring_drain_fast:
    ld c, b                     ; C = max bytes
    call uart_ring_free         ; A = free (0..255), Z=1 if full, destroys B
    jr z, uart_ring_df_full
    inc c
    dec c
    jr z, uart_ring_df_zero
    cp c
    jr c, uart_ring_df_cap
    ld a, c
uart_ring_df_cap:
    ld e, a                     ; E = remaining limit (1..255)
    push de                     ; save initial limit in stack E
uart_ring_df_span:
    ld a, (uart_ring_head)
    ld l, a                     ; L = old_head
    neg                         ; A = bytes to page end (0 when old_head == 0)
    jr z, uart_ring_df_span_e   ; old_head == 0: 256 bytes to end > E (<= 255)
    cp e
    jr c, uart_ring_df_span_ok  ; bytes to page end < E
uart_ring_df_span_e:
    ld a, e
uart_ring_df_span_ok:
    ld b, a                     ; B = span (1..255, never 0)
    ld a, (uart_ring_page)
    ld h, a                     ; HL = (page << 8) | old_head
    push hl                     ; save old_head in stack L
    call uart_read_block_now    ; preserves E; out: HL = end, D = room_left
    pop bc                      ; C = old_head
    ld a, l
    ld (uart_ring_head), a      ; publish wrapped low byte
    sub c                       ; A = bytes read in this span
    ld c, a
    ld a, e
    sub c
    ld e, a                     ; E = remaining limit
    jr z, uart_ring_df_done
    ld a, d
    or a
    jr z, uart_ring_df_span     ; D=0: first span filled to page end -> wrap
uart_ring_df_done:
    pop bc                      ; C = initial limit
    ld a, c
    sub e                       ; A = total bytes stored
    ld d, a
    call uart_ring_free         ; Z=1 if full
    ld a, d
    jr z, uart_ring_df_ret_full
    or a                        ; CF=0
    ret
uart_ring_df_ret_full:
    scf
    ret
uart_ring_df_full:
    xor a
    scf
    ret
uart_ring_df_zero:
    xor a
    ret
