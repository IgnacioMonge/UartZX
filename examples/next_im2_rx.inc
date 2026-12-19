; UART0 RX for an interrupt-driven game. Install uart_im2_rx_isr at IM2
; slot 1 and initialise the ring under DI. Use RX available for short replies.
; Include after next_im2_ring.inc. Do not mix with game_frame_loop.inc.
;
; Call game_im2_service under DI at startup and after each batch, even
; an empty one. A framing fault alone raises no RX-available interrupt.
; The ISR owns the FIFO while armed. It can pause even during the copy,
; before uart_ring_read publishes the new tail. Check the mask afterwards.
;
; CF=0 armed. CF=1 masked: if uart_rx_errors is set, recover and resync,
; otherwise consume more ring data before retrying. Destroys AF, BC, DE,
; HL and NextReg selection. Leaves interrupts disabled.

game_im2_service:
    ld a, (uart_rx_errors)
    or a
    jr nz, game_im2_pause
    ld bc, NEXTREG_SELECT
    ld a, NEXTREG_INT_EN_2
    out (c), a
    inc b
    in a, (c)
    and UART_IM2_RX_MASK
    jr z, game_im2_rearm
    ld b, UART_TX / 256         ; sample status only, leave the FIFO to the ISR
    in a, (c)
    and UART_ERROR_MASK
    ret z
    call uart_latch_rx_error
    jr game_im2_pause

game_im2_rearm:
    ld a, UART_IM2_RX_AVAIL
    call uart_im2_enable        ; enable edges BEFORE sampling residual data
    ld b, 255
    call uart_ring_drain_fast
    jr c, game_im2_pause
    ld a, (uart_rx_errors)
    or a
    ret z
game_im2_pause:
    call uart_im2_disable
    scf
    ret
