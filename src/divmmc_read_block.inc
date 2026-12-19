; Optional divmmc uart_read_block; include after divmmc_core.inc.
; No extra state. Contract and constants: divmmc_core.inc.

uart_read_block:
    ld d, b                     ; D = room
    ld bc, ZXUNO_ADDR
    ld a, b
    xor c                       ; #FC XOR #3B selects #C7 and clears CF
    out (c), a
    inc b
uart_read_block_first:
    in e, (c)                   ; S = RX ready, A keeps the selector
    ret p
    dec b
    dec a                       ; UART_DATA_REG = UART_STAT_REG - 1
    out (c), a
    inc b
    ini                         ; store, advance HL, restore BC = ZXUNO_ADDR
uart_read_block_status:
    inc a                       ; INI keeps A, restore UART_STAT_REG
    out (c), a
    inc b
    dec d
    scf                         ; INI leaves CF undefined on real hardware
    ret z                       ; no stack traffic for one byte
    push de                     ; save room only when another byte fits
    dec a                       ; hold the data selector across status probes
    ld e, UART_IDLE_POLLS
    ; Check for the next byte at +312 T across the 304..312 T Classic range.
uart_read_block_poll:
    in d, (c)
    jp m, uart_read_block_byte
    in d, (c)
    jp m, uart_read_block_byte
    in d, (c)
    jp m, uart_read_block_byte
    dec e
    jr z, uart_read_block_last
    in d, (c)
    jp p, uart_read_block_poll
uart_read_block_byte:
    dec b
    out (c), a
    inc b
    ini
    pop de
    jr uart_read_block_status
uart_read_block_last:
    adc a, e                    ; E=0, CF=1 from SCF: #C6 -> #C7 and CF=0
    pop de
    jr uart_read_block_first    ; one last poll with room restored
