; Non-blocking polling step. Use next_im2_rx.inc instead with UART0 RX IRQs.
; Works with either Next or divMMC/ZX-Uno. Define two aliases before including:
;   Next:
;     GAME_RING_DRAIN EQU uart_ring_drain_fast
;     GAME_TRY_WRITE  EQU uart_try_write
;   divMMC / ZX-Uno:
;     GAME_RING_DRAIN EQU uart_ring_drain
;     GAME_TRY_WRITE  EQU uart_try_write_fast
;
; Once per frame is for paced messages only. At 2 Mbaud 8N1, 4000 bytes
; arrive per 50 Hz frame and the Next's empty FIFO fills in 2.56 ms.
; For continuous input, negotiate flow control or service RX between frames.
; divMMC / ZX-Uno holds one byte per direction and the next takes about 304 T,
; so a call usually moves one byte each way whatever B and C allow: about
; 50 B/s at one call per 50 Hz frame. Use uart_read_block for longer replies.
; Consume the ring between calls (uart_ring_read for batches). At 28 MHz
; the tests service 128 bytes every 17920 T with C=0, including the copy.
; Budget TX, processing, wait states and interrupts for your own workload.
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
