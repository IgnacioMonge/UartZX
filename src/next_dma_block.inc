; Optional zxnDMA (port 0x6B) burst RX block leaf for ZX Spectrum Next.
; Include after next_core.inc; requires next_vars.inc.
;
; Hardware validation & caveats (Next core 3.02.04, board ID 2, 2 Mbaud RTS/CTS):
;   - Verified on physical Next hardware: 16384/16384 B RX (38 zxnDMA bursts =
;     14592 B + tail fallback), 0 mismatches, 0 UART errors.
;   - That run used the 1.0.0 body. The code was rearranged afterwards, the
;     fixed values now go out with OTIR, and this version has not run on
;     hardware. OTIR leaves its count on the high address byte; the core
;     decodes only the low one for this port (ports.txt). A one-off run of
;     both bodies over 2000 random cases, not kept here, found the same
;     values in the same order and the same results;
;     tests/test_next_phase3.py pins the bytes written to port 0x6B.
;   - TX DMA to UART_TX (0x133B) is intentionally omitted: real Next core
;     3.02.04 silicon re-transmits stale TX FIFO BRAM contents across A->B
;     (default, 4T, 2T) and B->A (0x79) DMA modes. Use uart_write_block_fast
;     (next_write_block.inc, 117 T per ready pair plus span overhead) for TX.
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
    ld a, UART_TX / 256
    in a, (UART_TX & 0xFF)      ; status: IN A,(n) puts A on the high address byte
    and UART_ERROR_MASK + UART_RX_NEAR_FULL
    jr z, uart_dma_abort_zero   ; below 384 bytes, no error: the common refusal
    cp UART_RX_NEAR_FULL
    jr z, uart_dma_rx_go        ; near full and clean, CF=0
    call uart_latch_rx_error    ; an error bit, with or without near full
uart_dma_abort_zero:
    xor a                       ; CF=0
    ld b, a
    ld c, a
    ret
uart_dma_rx_go:
    ex de, hl                   ; DE = dst (Port B)
    ld hl, UART_DMA_RX_MAX
    sbc hl, bc                  ; CF=0 on entry
    jr nc, uart_dma_len_ok      ; room <= 384
    ld bc, UART_DMA_RX_MAX      ; clamp
uart_dma_len_ok:
    ld a, i                     ; P/V = IFF2
    di
    push af                     ; [AF_iff]
    push bc                     ; [len, AF_iff]
    ld hl, uart_dma_program
    ld bc, 4 * 256 + UART_DMA_PORT ; the port decodes only its low byte
    otir                        ; reset, WR0, port A
    ex (sp), hl                 ; HL = len, table pointer on the stack
    out (c), l
    out (c), h
    ex (sp), hl
    ld b, 3
    otir                        ; WR1, WR2, WR4
    out (c), e                  ; Port B low
    out (c), d                  ; Port B high
    ld b, 3
    otir                        ; WR5, LOAD, ENABLE
    pop bc                      ; BC = len
    ex de, hl
    add hl, bc                  ; HL = dst + len
    pop af                      ; P/V = IFF2
    scf                         ; keeps P/V
    ret po
    ei
    ret
uart_dma_program:
    defb UART_DMA_RESET, UART_DMA_WR0_A2B, UART_RX & 0xFF, UART_RX / 256
    defb UART_DMA_WR1_IO_FIX, UART_DMA_WR2_MEM_INC, UART_DMA_WR4_CONT
    defb UART_DMA_WR5_STOP, UART_DMA_LOAD, UART_DMA_ENABLE
