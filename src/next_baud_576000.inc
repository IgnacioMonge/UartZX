; Next UART divisors for 576000 baud, indexed by NextReg 0x11 (video timing).
;     ld hl, uart_baud_576000
;     call uart_set_baud
uart_baud_576000:
    defw 49, 50, 51, 52, 54, 56, 57, 47
