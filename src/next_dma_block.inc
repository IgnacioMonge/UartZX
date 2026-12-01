; Optional zxnDMA (port 0x6B) burst RX block leaf for ZX Spectrum Next.
; Include after next_core.inc; requires next_vars.inc.
;
; Hardware validation & caveats (Next core 3.02.04, board ID 2, 2 Mbaud RTS/CTS):
;   - Verified on physical Next hardware: 16384/16384 B RX (38 zxnDMA bursts =
;     14592 B + tail fallback), 0 mismatches, 0 UART errors.
;   - TX DMA to UART_TX (0x133B) is intentionally omitted: real Next core
;     3.02.04 silicon re-transmits stale TX FIFO BRAM contents across A->B
;     (default, 4T, 2T) and B->A (0x79) DMA modes. Use uart_write_block_fast
;     (next_write_block.inc, 72 T/B) for TX.
;   - zxnDMA has NO per-byte hardware handshake with the UART FIFO: bursts run
;     ONLY when status bit 3 (RX_NEAR_FULL, >= 384 bytes in the 512-byte RX FIFO)
;     is set and uart_rx_errors == 0, clamped to 384 bytes.
;   - Single DMA owner: caller must ensure no concurrent zxnDMA user (audio,
;     sprites, blitter) runs while uart_dma_read_block executes.
;   - Uses exact zxnDMA length N (never writes length 0 to port 0x6B).
;
;   uart_dma_read_block   HL = dst, BC = room (0..65535). If RX_NEAR_FULL and
;                         no RX error is present or newly latched, transfers
;                         min(BC, 384) bytes from UART_RX (0x143B) to dst via
;                         zxnDMA and returns HL = dst + n, BC = n, CF = 1.
;                         Otherwise returns BC = 0, CF = 0, HL unchanged.
;                         Fall back to uart_read_block_now for < 384 B tails.
;                         Destroys A, DE; preserves IX, IY, IFF.

UART_RX_NEAR_FULL    EQU 0x08
UART_DMA_RX_MAX      EQU 384

UART_DMA_PORT        EQU 0x6B
UART_DMA_RESET       EQU 0xC3
UART_DMA_WR0_A2B     EQU 0x7D
UART_DMA_WR1_IO_FIX  EQU 0x2C
UART_DMA_WR2_MEM_INC EQU 0x10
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
    ld h, b
    ld l, c
    or a
    sbc hl, de
    jr c, uart_dma_len_ok
    jr z, uart_dma_len_ok
    ld b, d
    ld c, e                     ; clamp BC = 384
uart_dma_len_ok:
    pop de                      ; DE = dst (Port B)
    ld a, i                     ; P/V = IFF2
    di
    push af                     ; [AF_iff]
    push de                     ; [dst, AF_iff]
    push bc                     ; [len, dst, AF_iff]
    ld hl, UART_RX              ; HL = Port A (0x143B)
    ld bc, UART_DMA_PORT
    ld a, UART_DMA_RESET
    out (c), a
    ld a, UART_DMA_WR0_A2B
    out (c), a
    out (c), l                  ; Port A low
    out (c), h                  ; Port A high
    pop hl                      ; HL = len; stack: [dst, AF_iff]
    out (c), l                  ; Len low
    out (c), h                  ; Len high
    ld a, UART_DMA_WR1_IO_FIX
    out (c), a
    ld a, UART_DMA_WR2_MEM_INC
    out (c), a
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
    ld b, h
    ld c, l                     ; BC = len
    pop hl                      ; HL = dst
    pop af                      ; F = IFF2
    jp po, uart_dma_done
    ei
uart_dma_done:
    add hl, bc                  ; HL = dst + len
    scf
    ret
