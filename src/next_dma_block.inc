; Optional zxnDMA (port 0x6B) burst block transfer leaf for ZX Spectrum Next.
; Include after next_core.inc; requires next_vars.inc.
;
; Hardware caveats (ZX Spectrum Next core, src/serial/uart.vhd & dma.vhd):
;   - zxnDMA has NO per-byte hardware handshake with UART FIFOs. Every burst
;     below is strictly conditioned on one status read from UART_TX (0x133B):
;       * RX burst runs ONLY when status bit 3 (RX_NEAR_FULL, >= 384 bytes in
;         the 512-byte RX FIFO) is set and uart_rx_errors == 0, clamped to 384.
;       * TX burst runs ONLY when status bit 4 (TX_EMPTY, 64 free slots in the
;         64-byte TX FIFO; requires core >= 3.01.10) is set and uart_tx_failed
;         == 0, clamped to 64.
;   - Single DMA owner: caller must ensure no concurrent zxnDMA user (audio,
;     sprites, blitter) runs while uart_dma_* executes.
;   - Uses exact zxnDMA length N (never writes length 0 to port 0x6B).
;   - Real ZX Spectrum Next hardware validation for zxnDMA UART bursts is pending.
;
;   uart_dma_read_block   HL = dst, BC = room (0..65535). If RX_NEAR_FULL and
;                         no RX error is present or newly latched, transfers
;                         min(BC, 384) bytes from UART_RX (0x143B) to dst via
;                         zxnDMA and returns HL = dst + n, BC = n, CF = 1.
;                         Otherwise returns BC = 0, CF = 0, HL unchanged.
;                         Falls back to uart_read_block_now for < 384 B tails.
;                         Destroys A, DE; preserves IX, IY, IFF.
;   uart_dma_write_block  HL = src, BC = len (0..65535). Reads status once
;                         (latching any sticky RX errors). If TX_EMPTY and
;                         uart_tx_failed == 0, transfers min(BC, 64) bytes from
;                         src to UART_TX (0x133B) via zxnDMA and returns
;                         HL = src + n, BC = n, CF = 1. Otherwise returns
;                         BC = 0, CF = 0, HL unchanged.
;                         Destroys A, DE; preserves IX, IY, IFF.

UART_RX_NEAR_FULL    EQU 0x08
UART_TX_EMPTY        EQU 0x10
UART_DMA_RX_MAX      EQU 384
UART_DMA_TX_MAX      EQU 64

UART_DMA_PORT        EQU 0x6B
UART_DMA_RESET       EQU 0xC3
UART_DMA_WR0_A2B     EQU 0x7D
UART_DMA_WR1_IO_FIX  EQU 0x2C
UART_DMA_WR1_MEM_INC EQU 0x14
UART_DMA_WR2_MEM_INC EQU 0x10
UART_DMA_WR2_IO_FIX  EQU 0x28
UART_DMA_WR4_CONT    EQU 0xAD
UART_DMA_WR5_STOP    EQU 0x82
UART_DMA_LOAD        EQU 0xCF
UART_DMA_ENABLE      EQU 0x87

uart_dma_read_block:
    ld a, b
    or c
    ret z                       ; length 0 would program 65536 bytes on zxnDMA
    ld a, (uart_rx_errors)
    or a
    jr nz, uart_dma_abort_zero
    push bc                     ; save room
    ld bc, UART_TX
    in a, (c)
    ld d, a
    and UART_ERROR_MASK
    jr z, uart_dma_rx_clean
    ld a, d
    call uart_latch_rx_error
    pop bc
    jr uart_dma_abort_zero
uart_dma_rx_clean:
    ld a, d
    and UART_RX_NEAR_FULL
    jr nz, uart_dma_rx_go
    pop bc
uart_dma_abort_zero:
    ld bc, 0
    or a                        ; CF=0
    ret
uart_dma_rx_go:
    pop bc                      ; BC = room (> 0)
    push hl                     ; save dst across clamp
    ld de, UART_DMA_RX_MAX
    call uart_dma_clamp         ; BC = len (1..384)
    pop de                      ; DE = dst (Port B)
    push de                     ; save dst for final HL = dst + BC
    ld hl, UART_DMA_WR1_IO_FIX * 256 + UART_DMA_WR2_MEM_INC
    push hl                     ; [WR1/WR2, dst, ret]
    ld hl, UART_RX              ; HL = Port A (0x143B)
    jr uart_dma_exec

uart_dma_write_block:
    ld a, b
    or c
    ret z                       ; length 0 would program 65536 bytes on zxnDMA
    ld a, (uart_tx_failed)
    or a
    jr nz, uart_dma_abort_zero
    push bc                     ; save requested len
    ld bc, UART_TX
    in a, (c)
    ld d, a                     ; save status including sticky RX error bits
    and UART_ERROR_MASK
    jr z, uart_dma_tx_clean
    ld a, d
    call uart_latch_rx_error
uart_dma_tx_clean:
    ld a, d
    and UART_TX_EMPTY + UART_TX_FULL
    cp UART_TX_EMPTY
    jr z, uart_dma_tx_go
    pop bc
    jr uart_dma_abort_zero
uart_dma_tx_go:
    pop bc                      ; BC = len (> 0)
    push hl                     ; save src across clamp
    ld de, UART_DMA_TX_MAX
    call uart_dma_clamp         ; BC = len (1..64)
    pop de                      ; DE = src (Port A)
    push de                     ; save src for final HL = src + BC
    ld hl, UART_DMA_WR1_MEM_INC * 256 + UART_DMA_WR2_IO_FIX
    push hl                     ; [WR1/WR2, src, ret]
    ex de, hl                   ; HL = Port A (src)
    ld de, UART_TX              ; DE = Port B (0x133B)

; Common zxnDMA transfer engine.
; In: HL = Port A, DE = Port B, BC = length (> 0).
;     Stack: [WR1/WR2, return_buf, ret_caller].
; Out: HL = return_buf + length, BC = length, CF = 1, IFF restored.
uart_dma_exec:
    ld a, i                     ; P/V = IFF2
    di
    push af                     ; [AF_iff, WR1/WR2, buf, ret]
    push bc                     ; [len, AF_iff, WR1/WR2, buf, ret]
    ld bc, UART_DMA_PORT
    ld a, UART_DMA_RESET
    out (c), a
    ld a, UART_DMA_WR0_A2B
    out (c), a
    out (c), l                  ; Port A low
    out (c), h                  ; Port A high
    pop hl                      ; HL = len; stack: [AF_iff, WR1/WR2, buf, ret]
    out (c), l                  ; Len low
    out (c), h                  ; Len high
    ; From pop af to jp po below, NO instruction may modify F (P/V holds IFF2).
    pop af                      ; F = IFF2; stack: [WR1/WR2, buf, ret]
    ex (sp), hl                 ; HL = WR1/WR2; stack: [len, buf, ret]
    out (c), h                  ; WR1
    out (c), l                  ; WR2
    ld a, UART_DMA_WR4_CONT
    out (c), a
    out (c), e                  ; Port B low
    out (c), d                  ; Port B high
    ld a, UART_DMA_WR5_STOP
    out (c), a
    ld a, UART_DMA_LOAD
    out (c), a
    ld a, UART_DMA_ENABLE
    out (c), a
    pop bc                      ; BC = len
    pop hl                      ; HL = buf
    jp po, uart_dma_done
    ei
uart_dma_done:
    add hl, bc                  ; HL = buf + len
    scf
    ret

; Clamp unsigned BC to DE if BC > DE. Destroys HL, F.
uart_dma_clamp:
    ld h, b
    ld l, c
    or a
    sbc hl, de
    ret c
    ret z
    ld b, d
    ld c, e
    ret
