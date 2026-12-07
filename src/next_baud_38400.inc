; Next UART divisors for 38400 baud, indexed by NextReg 0x11 (video timing).
;     ld hl, uart_baud_38400
;     call uart_set_baud
uart_baud_38400:
    defw 729, 744, 767, 781, 807, 833, 859, 703
