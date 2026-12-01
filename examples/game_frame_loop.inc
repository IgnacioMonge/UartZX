; Non-blocking 50 Hz / 60 Hz game-frame network service step.
; Works with either Next or divMMC/ZX-Uno. Define two aliases before including:
;   Next:
;     GAME_RING_DRAIN EQU uart_ring_drain_fast
;     GAME_TRY_WRITE  EQU uart_try_write
;   divMMC / ZX-Uno:
;     GAME_RING_DRAIN EQU uart_ring_drain
;     GAME_TRY_WRITE  EQU uart_try_write_fast
;
; Keep B (RX budget) and C (TX budget) bounded well within your frame budget
; (69,888 T at 3.5 MHz; ~560,000 T at 28 MHz) so a busy network never drops a
; video frame. At 2 Mbaud on Next without CTS, draining up to 255 bytes per
; frame keeps well ahead of the ~200 B/ms wire rate (~16,900 T worst-case).
;
; In:  HL = pending TX buffer, B = max RX bytes (0..255), C = max TX bytes (0..255)
; Out: A  = RX bytes moved into the 256-byte ring (0..B)
;      HL = advanced TX buffer pointer, C = unsent TX bytes remaining (0..initial_C)
; Destroys B, DE. Caller checks uart_rx_errors / uart_tx_failed as needed.

game_net_frame_step:
    push hl
    push bc
    call GAME_RING_DRAIN        ; A = RX bytes stored into ring
    pop bc
    pop hl
    push af                     ; preserve RX count
    inc c
    dec c
    jr z, game_net_frame_done
game_net_tx_next:
    ld a, (hl)
    push hl
    push bc
    ld l, a                     ; byte in A (Next) and L (divMMC)
    call GAME_TRY_WRITE         ; CF=0 accepted, CF=1 busy/latched
    pop bc
    pop hl
    jr c, game_net_frame_done
    inc hl
    dec c
    jr nz, game_net_tx_next
game_net_frame_done:
    pop af                      ; A = RX bytes stored
    ret
