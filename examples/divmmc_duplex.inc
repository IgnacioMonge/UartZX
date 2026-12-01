; Interleave RX with bounded TX retries. Include after divmmc_try_write_fast.inc.
; The ESP must honour CTS. HL = TX pointer, B = bytes to send (0..255).
; DE = RX pointer, C = available space (0..255). Use separate buffers.
; On every return HL/B describe unsent TX, DE/C the next RX slot/room.
; CF=0 all TX accepted. CF=1 current byte unsent: check uart_tx_failed.
; With a clear latch the caller can resume at HL/B within its own deadline.
; RX may still be on the wire when TX finishes.

divmmc_duplex_send:
    ld a, b
    or a
    ret z
    ld a, (uart_tx_failed)      ; reject a failed session before consuming RX
    or a
    scf
    ret nz
divmmc_duplex_next:
    ld a, c
    or a
    jr z, divmmc_duplex_tx      ; no RX room: leave any held byte for CTS
    push bc
    call uart_read              ; drain RX during TX busy window / drop RTS early
    pop bc
    jr nc, divmmc_duplex_tx
    ld (de), a
    inc de
    dec c
divmmc_duplex_tx:
    push hl                     ; keep the TX cursor until this byte is accepted
    ld l, (hl)                  ; both UART entries preserve HL and DE
    ld h, 16                    ; example policy: at most 16 attempts per byte
divmmc_duplex_attempt:
    push bc
    call uart_try_write_fast    ; NC=sent; C+NZ=busy (S=RX ready, BC=ZXUNO_REG)
    pop bc                      ; POP preserves CF, Z and S
    jr nc, divmmc_duplex_accepted
    jp p, divmmc_duplex_retry   ; S=0: no RX byte waiting (zero extra I/O)
    ld a, c
    or a
    jr z, divmmc_duplex_retry   ; full buffer: leave the held byte in the UART
    push bc
    ld bc, ZXUNO_REG
    call uart_read_sampled      ; take the confirmed byte without re-polling status
    pop bc
    ld (de), a
    inc de
    dec c
divmmc_duplex_retry:
    dec h
    jr nz, divmmc_duplex_attempt
    pop hl
    scf
    ret
divmmc_duplex_accepted:
    pop hl
    inc hl
    djnz divmmc_duplex_next
    ret                         ; CF=0 from the accepted attempt
