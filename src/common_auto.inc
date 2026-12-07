; sjasmplus only: the backend-independent leaves, each assembled only when its
; entry point is referenced. Included by <backend>_auto.inc; do not include it
; directly. Dependents come before the leaves they call.

    IFUSED uart_write_string
        include "send_string.inc"
    ENDIF
    IFUSED uart_write_block
        include "send_block.inc"
    ENDIF
    IFUSED uart_ring_drain
        include "ring256_drain.inc"
    ENDIF
    IFUSED uart_ring_read
        include "ring256_read.inc"
    ENDIF
uartzx_auto_ring_init = 0
    IFUSED uart_ring_init
uartzx_auto_ring_init = 1
    ENDIF
    IFUSED uart_ring_clear
uartzx_auto_ring_init = 1
    ENDIF
    IF uartzx_auto_ring_init
        include "ring256_init.inc"
    ENDIF
    IFUSED uart_ring_used
        include "ring256_used.inc"
    ENDIF
    IFUSED uart_ring_free
        include "ring256_free.inc"
    ENDIF
    IFUSED uart_ring_push
        include "ring256_push.inc"
    ENDIF
    IFUSED uart_ring_pop
        include "ring256_pop.inc"
    ENDIF
