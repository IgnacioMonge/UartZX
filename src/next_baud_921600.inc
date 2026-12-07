; Next UART divisors for 921600 baud, indexed by NextReg 0x11 (video timing).
; The nearest divisors are within 1.36 % of the rate (worst: video timing 3, -1.36 %).
;     ld hl, uart_baud_921600
;     call uart_set_baud
uart_baud_921600:
    defw 30, 31, 32, 33, 34, 35, 36, 29
