; Optional ZX Spectrum Next Hardware IM2 UART0 RX interrupt ring feeder.
; Include after next_core.inc, next_read_block_now.inc and next_ring256_fast.inc.
; Requires next_vars.inc and ring256_vars.inc. The application adds
; ring256_init.inc and ring256_pop.inc or ring256_read.inc.
;
; Hardware model & integration notes (ZX Spectrum Next core >= 3.02.00):
;   - Caller owns NextReg 0xC0 (Hardware IM2 enable + vector LSB bits 7..5),
;     Z80 IM 2 setup, and vector table slot 1 (offset +2/+3 -> uart_im2_rx_isr).
;   - Call uart_ring_init BEFORE uart_im2_enable so uart_ring_page is valid.
;   - While armed, only the ISR drains UART0 RX and advances uart_ring_head.
;     Main code consumes via uart_ring_pop or uart_ring_read. Mask RX or use
;     DI during re-arm, error checks and recovery; masking leaves a request
;     already latched, see uart_im2_disable. TX status reads can also latch
;     RX errors (non-atomic read/modify/write). Serialize each attempt with
;     the ISR, using uart_try_write to keep the masked interval short.
;   - Anti-livelock, Early-RETI & NextReg 0xCA semantics (ZX Next FPGA VHDL / 3.02.04):
;     In im2_peripheral.vhd / im2_device.vhd, IM2 pending latch im2_int_req sets
;     only on a rising edge of uart0_rx_avail or uart0_rx_near_full while 0xC6
;     enables it, and clears ONLY on RETI (ED 4D) via o_isr_serviced -- writing
;     NextReg 0xCA clears only software status int_status, so the ISR does not
;     write it: bits 0..1 stay set after the first byte until the application
;     clears them. The 1.0.0 handler, which wrote it, ran on a physical Next;
;     this one has not. At 2 Mbaud (5 us/B), draining before RETI hits a blind
;     window where a byte arriving in the epilogue sets a rising edge that RETI
;     immediately wipes while FIFO != 0, deadlocking future IRQs. Calling
;     uart_im2_early_reti (DI; CALL ...; RETI)
;     BEFORE uart_ring_drain_fast clears im2_int_req and releases S_ISR->S_0
;     while IFF2=0 keeps IFF1=0 across T80N RETI; exiting via EI; RET leaves
;     zero blind window. Trade-off: Early-RETI releases o_dma_int for ANY
;     zxnDMA transfer interrupted via NextReg 0xCE (including mem-to-mem
;     copies), allowing DMA to reclaim the bus before uart_ring_drain_fast runs;
;     without hardware flow control, bound DMA bursts to the RX FIFO margin and
;     never mix UART0 HW IM2 with UART0 DMA simultaneously.
;     Callers arming or re-arming 0xC6 MUST enable 0xC6 BEFORE draining residual
;     FIFO bytes, then check BOTH CF=1 (call uart_im2_disable if ring full) AND
;     uart_rx_errors!=0 (framing/overflow can leave FIFO bytes unread while
;     returning CF=0 / A=0 -- mask RX and recover via uart_flush before retry).
;     If uart_ring_drain_fast fills the ring (CF=1) or sees uart_rx_errors!=0,
;     uart_im2_rx_isr masks NextReg 0xC6 bits 0..1 before RET so main-line code
;     regains CPU to drain/flush and re-arm.
;
;   uart_im2_enable   A = mode (masked to 0x03: 0x01 = RX available, 0x02 = RX
;                     near-full >= 384 B [overrides bit 0 in hardware], 0 = off).
;                     Updates NextReg 0xC6 atomically preserving bits 2..7 and
;                     IFF. Destroys A, BC, D; preserves E, HL, IX, IY, IFF.
;                     Leaves NextReg 0xC6 selected at 0x243B.
;   uart_im2_disable  Clears NextReg 0xC6 bits 0..1 atomically preserving bits
;                     2..7 and IFF. Destroys A, BC, D; preserves E, HL, IX, IY.
;                     Leaves NextReg 0xC6 selected at 0x243B. It does not cancel
;                     a request already latched: after a call under DI the ISR
;                     can still run once when interrupts come back. Before
;                     polling RX or reusing the ring page run EI and NOP, then
;                     empty the ring.
;   uart_im2_rx_isr   Hardware IM2 ISR entry for UART0 Rx. Preserves AF, BC,
;                     DE, HL, NEXTREG_SELECT (0x243B), IX, IY; clears HW IM2
;                     state via Early-RETI before drain and exits via EI ; RET.
;                     Stack: 20 bytes at most, the interrupted PC included
;                     (18 below it on a first-span error during a wrap).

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
    ret po
    ei
    ret

uart_im2_rx_isr:
    di                          ; guarantee IFF1=IFF2=0 so T80N RETI keeps IFF1=0
    call uart_im2_early_reti    ; release HW IM2 S_ISR->S_0 & clear im2_int_req BEFORE drain
    push af
    push bc
    push de
    push hl
    ld b, 255
    call uart_ring_drain_fast   ; A = stored, CF=1 if ring full
    jr c, uart_im2_isr_mask     ; prevent livelock when ring cannot take more
    ld a, (uart_rx_errors)
    or a
    jr z, uart_im2_isr_done
uart_im2_isr_mask:
    ld bc, NEXTREG_SELECT
    in a, (c)
    push af                     ; preserve caller's selected NextReg
    call uart_im2_disable       ; IFF2=0 here: returns with interrupts off
    pop af
    ld bc, NEXTREG_SELECT
    out (c), a
uart_im2_isr_done:
    pop hl
    pop de
    pop bc
    pop af
    ei
    ret

uart_im2_early_reti:
    reti
