; AY bit-banged driver that sizes itself. sjasmplus only.
;
;     include "UartZX/src/ay_auto.inc"
;
; assembles ay_core.inc and, of every optional leaf, only those whose entry
; points the program references. See next_auto.inc for how IFUSED selects,
; and ay_core.inc for where this code and its stack may live.
; State is not included: put ay_vars.inc, and ring256_vars.inc when the ring
; is used, in RAM. z88dk-z80asm: the library of bindings/z88dk.

    IFUSED uart_init_keep_mixer
        include "ay_init_keep_mixer.inc"
    ENDIF
    include "ay_core.inc"
    IFUSED uart_esp_set_9600
        include "ay_speed.inc"
    ENDIF

    include "common_auto.inc"

    IFUSED uart_flush
        include "ay_flush.inc"
    ENDIF
    IFUSED uart_read_block
        include "ay_read_block.inc"
    ENDIF
    IFUSED uart_ready
        include "ay_ready.inc"
    ENDIF
