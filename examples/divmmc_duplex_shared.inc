; Alternative to divmmc_duplex.inc for sustained simultaneous traffic.
; Include just one version after divmmc_try_write_fast.inc. Same entry and
; contract: HL/B = TX pointer/count, DE/C = RX pointer/room (0..255).
; CF=1 leaves the unsent suffix in HL/B. Check uart_tx_failed before retry.
; Both buffers advance independently. RX may continue after the last TX.
; Exclusive UART access and ESP CTS required. Any ISR using ZXUNO_ADDR
; must restore the selection. Benchmark with your ESP: phase matters.
;
; Historical filename. Stagger RX and TX polls so each sees its own ready
; edge. The two status selections have different timing on purpose.
; With C=0 leave RX held. At most 16 status reads per pending TX byte.

divmmc_duplex_send:
    ld a, b
    or a
    ret z
    ld a, (uart_tx_failed)
    or a
    scf
    ret nz
divmmc_duplex_next:
    push hl
    ld l, (hl)
    ld h, UART_DATA_REG
    ld a, c
    sub 1                       ; carry = no RX room, preserved by status setup
    push bc
    call divmmc_duplex_status
    jr c, divmmc_duplex_tx_only
    in a, (c)
    add a, a
    jr nc, divmmc_duplex_no_rx
divmmc_duplex_rx:
    dec b
    out (c), h
    inc b
    in a, (c)
    pop bc
    ld (de), a
    inc de
    dec c
    ld a, (uart_tx_failed)
    or a
    jr nz, divmmc_duplex_unsent
    push bc
    ld bc, ZXUNO_ADDR
    ld a, UART_STAT_REG
    out (c), a
    inc b
    in a, (c)
    and UART_BYTE_SENDING
    jr nz, divmmc_duplex_late_tx
divmmc_duplex_commit:
    dec b
    out (c), h
    inc b
    out (c), l
    pop bc
divmmc_duplex_accepted:
    pop hl
    inc hl
    djnz divmmc_duplex_next
    ret

divmmc_duplex_unsent:
    pop hl
    scf
    ret

divmmc_duplex_tx_only:
    in a, (c)
    and UART_BYTE_SENDING
    jr z, divmmc_duplex_commit
    ld h, 14
    jr divmmc_duplex_resample

divmmc_duplex_late_tx:
    ld h, 11                    ; reserve up to three RX polls and two TX polls
divmmc_duplex_resample:
    in a, (c)
    and UART_BYTE_SENDING
    jr nz, divmmc_duplex_try
    ld h, UART_DATA_REG
    jr divmmc_duplex_commit

divmmc_duplex_no_rx:
    in a, (c)
    jp m, divmmc_duplex_rx
    in a, (c)
    jp m, divmmc_duplex_rx
    and UART_BYTE_SENDING
    jp z, divmmc_duplex_commit
    ld h, 13
divmmc_duplex_try:
    call uart_try_write_fast
    pop bc
    jp nc, divmmc_duplex_accepted
    jp z, divmmc_duplex_unsent
    ld a, c
    jp p, divmmc_duplex_count
    or a
    jr z, divmmc_duplex_count
    push bc
    ld bc, ZXUNO_REG
    call uart_read_sampled
    pop bc
    ld (de), a
    inc de
    dec c
divmmc_duplex_count:
    jr $+2                      ; 12 T delay, last poll at >=2497 T with early RX
    dec h
    jr z, divmmc_duplex_unsent
    push bc
    jr divmmc_duplex_try
divmmc_duplex_status:
    ld bc, ZXUNO_ADDR
    ld a, UART_STAT_REG
    out (c), a
    inc b
    ret
