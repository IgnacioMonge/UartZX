; UartZX z88dk library module: C wrapper, uartzx_flush_budget.
    INCLUDE "lib/uartzx_syms.inc"
    SECTION code_user
_uartzx_flush_budget:
    ex de, hl                   ; fastcall samples in HL -> DE
    call uart_flush_budget
    sbc a, a
    and 1
    ld l, a
    ld h, 0
    ret
