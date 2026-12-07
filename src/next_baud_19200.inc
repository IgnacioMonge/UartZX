; Next UART divisors for 19200 baud, indexed by NextReg 0x11 (video timing).
;     ld hl, uart_baud_19200
;     call uart_set_baud
uart_baud_19200:
    defw 1458, 1488, 1535, 1563, 1615, 1667, 1719, 1406
