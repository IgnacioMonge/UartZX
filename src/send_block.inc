; Optional block send; requires uart_write from any core. No extra state.

; HL = data, BC = length. CF=0 all sent. CF=1 a byte was not sent, HL at that
; byte and BC = bytes left. Destroys A.
; On the Next nothing is read while it sends: the 512-byte RX FIFO takes what
; arrives meanwhile, and a byte that does not fit is lost (the overflow still
; latches). At 2 Mbaud 8N1 an empty FIFO fills in 2.56 ms. Drain RX before
; sending and budget through the next data read, including time after RET.
; The same constraint applies to uart_write_block_fast. For unpredictable
; CTS stalls, service RX between uart_try_write attempts. The divMMC and AY
; ports rely on the ESP honouring CTS.
uart_write_block:
    ld a, b
    or c
    ret z
uart_write_block_byte:
    ld a, (hl)
    call uart_write
    ret c
    cpi                         ; advance HL, decrement BC; CF stays clear
    jp pe, uart_write_block_byte ; P/V means bytes remain
    ret
