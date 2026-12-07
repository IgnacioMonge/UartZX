; Optional 256-byte page-aligned SPSC circular RX ring (255-byte capacity).
; Include after any core (<backend>_core.inc or <backend>.inc) and include
; ring256_vars.inc once in writable RAM/BSS.
; Written in the syntax sjasmplus and z88dk-z80asm share: plain Z80 only.
; This file is the whole ring. Each routine is also a leaf of its own, to
; assemble only the ones called: ring256_init.inc, ring256_used.inc,
; ring256_free.inc, ring256_push.inc, ring256_pop.inc, ring256_drain.inc.
;
;   uart_ring_init   A = high byte of 256-byte aligned buffer (0xXX00..0xXXFF).
;                    Clears head and tail. Destroys A.
;   uart_ring_clear  Clears head and tail, keeping page. Destroys A.
;   uart_ring_used   Out: A = bytes queued (0..255), Z=1 if empty. Destroys B.
;   uart_ring_free   Out: A = free slots (0..255), Z=1 if full. Destroys B.
;   uart_ring_push   A = byte. Out: CF=1 stored, CF=0 full. Destroys A, B, HL.
;   uart_ring_pop    Out: CF=1 and A = byte, or CF=0 empty. Destroys HL.
;   uart_ring_drain  B = max bytes (0 = none, 1..255). Drains via uart_read up
;                    to min(B, free), stopping on empty, error latch or full.
;                    Out: A = bytes stored (0..255), CF=1 if ring is full.
;                    Destroys BC, DE, HL; preserves IX, IY.

    include "ring256_init.inc"
    include "ring256_used.inc"
    include "ring256_free.inc"
    include "ring256_push.inc"
    include "ring256_pop.inc"
    include "ring256_drain.inc"
