#ifndef UARTZX_H
#define UARTZX_H

#include <stdint.h>

/*
 * C bindings for UartZX (divMMC / ZX-Uno, ZX Spectrum Next and AY-3-8912).
 * Link exactly one backend: its library (uartzx_next.lst, uartzx_divmmc.lst or
 * uartzx_ay.lst, built with z88dk-z80asm -x), from which only the functions
 * the program calls are linked, or its whole object (uartzx_<backend>.asm).
 * Multi-argument functions use __smallc __z88dk_callee with 16-bit args so the
 * stack layout is identical across sccz80, zsdcc_iy, and zsdcc_ix.
 */

#define UARTZX_NO_BYTE        (-1)

#define UARTZX_ERR_OVERFLOW   0x04u
#define UARTZX_ERR_FRAMING    0x40u
#define UARTZX_ERR_RECOVERY   0x80u   /* AY: a flush gave up before the line went quiet */

#define UARTZX_TX_OK          0u
#define UARTZX_TX_BUSY        1u
#define UARTZX_TX_FAILED      2u
#define UARTZX_TX_BUSY_RX     0x81u   /* divMMC: TX busy and an RX byte is held */

/*
 * Shared API (every backend). On AY a write always succeeds: uartzx_write and
 * uartzx_try_write return 0 and uartzx_tx_failed stays 0. The AY routines
 * that touch the port return with interrupts enabled; those that receive or
 * flush use the alternate registers. On AY uartzx_ready sees only a second
 * byte already held, so a loop that waits for it never ends: poll with
 * uartzx_read.
 */
extern void uartzx_init(void);
extern int16_t uartzx_read(void);
extern int16_t uartzx_read_raw(void);
extern uint8_t uartzx_ready(void);
extern uint8_t uartzx_write(uint8_t byte) __z88dk_fastcall;
extern uint8_t uartzx_try_write(uint8_t byte) __z88dk_fastcall;
extern uint8_t uartzx_flush(void);

/*
 * Read up to min(room, 256) bytes into buf. room == 0 returns 0 safely.
 * divMMC: stops after a brief idle window; Next: stops on idle or RX error;
 * AY: stops when a read times out or finds a bad stop bit.
 */
extern uint16_t uartzx_read_block(uint8_t *buf, uint16_t room) __smallc __z88dk_callee;

/* Send up to len bytes from buf; returns exact byte count accepted (0..len). */
extern uint16_t uartzx_write_block(const uint8_t *buf, uint16_t len) __smallc __z88dk_callee;

/* Send NUL-terminated string; returns 0 if completely sent, 1 on TX failure. */
extern uint8_t uartzx_write_string(const char *s) __z88dk_fastcall;

/* Nonzero when a previous blocking TX timed out (cleared only by uartzx_init). */
extern uint8_t uartzx_tx_failed(void);

/*
 * RX error bits latched since the last completed flush or init: UARTZX_ERR_*.
 * While not zero, guarded reads report nothing. Always 0 on divMMC, whose
 * UART reports no receive errors.
 */
extern uint8_t uartzx_rx_errors(void);

/*
 * Optional 256-byte page-aligned SPSC circular RX ring (255-byte capacity).
 * buf256 MUST be 256-byte aligned: (((uint16_t)buf256) & 0xFFu) == 0.
 */
extern void uartzx_ring_init(uint8_t *buf256) __z88dk_fastcall;
extern void uartzx_ring_clear(void);
extern uint8_t uartzx_ring_used(void);
extern uint8_t uartzx_ring_free(void);
extern uint8_t uartzx_ring_push(uint8_t byte) __z88dk_fastcall;   /* 1 stored, 0 full */
extern int16_t uartzx_ring_pop(void);                             /* 0..255 or -1 */
extern uint8_t uartzx_ring_drain(uint8_t max_bytes) __z88dk_fastcall;
/* Copy up to min(room, 255) queued bytes to buf and free them; returns the count. */
extern uint16_t uartzx_ring_read(uint8_t *buf, uint16_t room) __smallc __z88dk_callee;

#define UARTZX_DMA_RX_MAX     384u
#define UARTZX_IM2_RX_AVAIL   0x01u
#define UARTZX_IM2_RX_NEAR_FULL 0x02u

/* ZX Spectrum Next extensions (Next backend only) */
extern uint16_t uartzx_read_block_now(uint8_t *buf, uint16_t room) __smallc __z88dk_callee;
extern uint16_t uartzx_dma_read_block(uint8_t *buf, uint16_t room) __smallc __z88dk_callee;
extern uint8_t uartzx_flush_budget(uint16_t samples) __z88dk_fastcall;
extern uint8_t uartzx_tx_idle(void);
extern void uartzx_flow_enable(void);
extern void uartzx_flow_disable(void);
extern void uartzx_im2_enable(uint8_t mode) __z88dk_fastcall;
extern void uartzx_im2_disable(void);
extern void uartzx_im2_rx_isr(void);
extern void uartzx_esp_reset_assert(void);
extern void uartzx_esp_reset_release(void);
/*
 * Resets the ESP and expansion bus for 25 HALTs. Enable interrupts first
 * (intrinsic_ei() after the default +zxn startup) or the wait can hang.
 * For about 25 frames, enable only the video frame interrupt. Other IRQs
 * shorten the hold. Use _assert and _release for a timed pulse of your own.
 */
extern void uartzx_esp_reset(void);
/* After uartzx_init(), the saved timing avoids NextReg access and IRQ masking. */
extern void uartzx_set_baud(const uint16_t *table) __z88dk_fastcall;
/* Pass &table[timing] to switch without reading NextRegs or masking IRQs. */
extern void uartzx_set_divisor(const uint16_t *entry) __z88dk_fastcall;

extern const uint16_t uartzx_baud_9600[8];
extern const uint16_t uartzx_baud_19200[8];
extern const uint16_t uartzx_baud_38400[8];
extern const uint16_t uartzx_baud_57600[8];
extern const uint16_t uartzx_baud_115200[8];
extern const uint16_t uartzx_baud_230400[8];
extern const uint16_t uartzx_baud_460800[8];
extern const uint16_t uartzx_baud_576000[8];
extern const uint16_t uartzx_baud_921600[8];
extern const uint16_t uartzx_baud_1152000[8];
extern const uint16_t uartzx_baud_2000000[8];
extern const uint16_t uartzx_baud_khz_1152000[8];
extern const uint16_t uartzx_baud_khz_2000000[8];

/* AY-3-8912 extensions (AY backend only) */
extern void uartzx_init_keep_mixer(void);   /* as uartzx_init, keeping tone and noise */
extern void uartzx_esp_set_9600(void);      /* persistent AT+UART_DEF, sent at 115200 baud */

#endif
