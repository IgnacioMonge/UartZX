; Next UART divisors for 460800 baud, indexed by NextReg 0x11 (video timing).
; The nearest divisors are within 0.69 % of the rate (worst: video timing 7, -0.69 %).
;     ld hl, uart_baud_460800
;     call uart_set_baud
uart_baud_460800:
    defw 61, 62, 64, 65, 67, 69, 72, 59
