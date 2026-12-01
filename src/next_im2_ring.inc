; Optional ZX Spectrum Next Hardware IM2 UART0 RX interrupt ring feeder.
; Include after next_core.inc, next_read_block_now.inc, ring256.inc and
; next_ring256_fast.inc. Requires next_vars.inc and ring256_vars.inc.
;
; Hardware model & integration notes (ZX Spectrum Next core >= 3.02.00):
;   - Caller owns NextReg 0xC0 (Hardware IM2 enable + vector LSB bits 7..5),
;     Z80 IM 2 setup, and vector table slot 1 (offset +2/+3 -> uart_im2_rx_isr).
;   - Call uart_ring_init BEFORE uart_im2_enable so uart_ring_page is valid.
;   - SPSC discipline: uart_im2_rx_isr is the sole writer to the UART0 RX FIFO
;     and uart_ring_head; main-line code reads RX data ONLY via uart_ring_pop
;     and reads uart_rx_errors / flushes only while UART0 RX IRQ is masked or
;     under DI. If main-line code calls uart_write while IM2 RX is active and
;     uart_write sees an RX error, main-line uart_latch_rx_error is a non-atomic
;     RMW on uart_rx_errors; wrap TX/error checks with DI if mixed with IRQs.
;   - Anti-livelock backpressure: if uart_ring_drain_fast fills the ring (CF=1)
;     or sees uart_rx_errors != 0, uart_im2_rx_isr clears NextReg 0xC6 bits 0..1
;     before RETI so main-line code regains CPU to drain/flush and re-arm.
;   - Real ZX Spectrum Next hardware validation for IM2 UART0 is pending.
;
;   uart_im2_enable   A = mode (masked to 0x03: 0x01 = RX available, 0x02 = RX
;                     near-full >= 384 B [overrides bit 0 in hardware], 0 = off).
;                     Updates NextReg 0xC6 atomically preserving bits 2..7 and
;                     IFF. Destroys A, BC, D; preserves E, HL, IX, IY, IFF.
;   uart_im2_disable  Clears NextReg 0xC6 bits 0..1 atomically preserving bits
;                     2..7 and IFF. Destroys A, BC, D; preserves E, HL, IX, IY.
;   uart_im2_rx_isr   Hardware IM2 ISR entry for UART0 Rx. Preserves AF, BC,
;                     DE, HL, NEXTREG_SELECT (0x243B), IX, IY and exits via
;                     EI ; RETI.

NEXTREG_INT_EN_2     EQU 0xC6
NEXTREG_INT_STAT_2   EQU 0xCA
UART_IM2_RX_AVAIL    EQU 0x01
UART_IM2_RX_NEAR_FULL EQU 0x02
UART_IM2_RX_MASK     EQU 0x03

uart_im2_disable:
    xor a
uart_im2_enable:
    and UART_IM2_RX_MASK
    ld d, a                     ; requested bits 0..1
    ld a, i                     ; P/V = IFF2
    di
    push af
    ld bc, NEXTREG_SELECT
    ld a, NEXTREG_INT_EN_2
    out (c), a
    inc b                       ; NEXTREG_DATA
    in a, (c)
    and 0xFC                    ; preserve bits 2..7 (UART0 TX, UART1)
    or d
    out (c), a
    pop af
    jp po, uart_im2_en_done
    ei
uart_im2_en_done:
    ret

uart_im2_rx_isr:
    push af
    push bc
    push de
    push hl
    ld bc, NEXTREG_SELECT
    in a, (c)
    push af                     ; preserve caller's selected NextReg
    ld b, 255
    call uart_ring_drain_fast   ; A = stored, CF=1 if ring full
    jr c, uart_im2_isr_mask     ; prevent livelock when ring cannot take more
    ld a, (uart_rx_errors)
    or a
    jr z, uart_im2_isr_ack
uart_im2_isr_mask:
    ld bc, NEXTREG_SELECT
    ld a, NEXTREG_INT_EN_2
    out (c), a
    inc b
    in a, (c)
    and 0xFC                    ; mask UART0 RX bits 0..1, preserve bits 2..7
    out (c), a
uart_im2_isr_ack:
    ld bc, NEXTREG_SELECT
    ld a, NEXTREG_INT_STAT_2
    out (c), a
    inc b
    ld a, UART_IM2_RX_MASK      ; write-1-to-clear UART0 RX interrupt status
    out (c), a
    pop af                      ; restore caller's selected NextReg
    ld bc, NEXTREG_SELECT
    out (c), a
    pop hl
    pop de
    pop bc
    pop af
    ei
    reti
