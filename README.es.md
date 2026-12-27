# UartZX

[English](README.md) | **Español** | [Français](README.fr.md) | [Deutsch](README.de.md)

Drivers UART compartidos en ensamblador Z80 para módulo Wi-Fi ESP y bindings C para `z88dk` en ZX Spectrum (divMMC/ZX-Uno, ZX Spectrum Next, AY-3-8912) tras una misma API portátil.

| Backend | Hardware y baudios | Núcleo mínimo | Completo compatible | RAM estado | Resultados de pruebas anteriores |
|---|---|---:|---:|---:|---|
| **divMMC / ZX-Uno** | `#FC3B`/`#FD3B` (divTIESUS, ZX-Uno), fijo `115200` | `77 B` | `167 B` | `1 B` | divTIESUS físico a 3,5 MHz · [dúplex sostenido](docs/divmmc-ab.md#fast-duplex-on-divtiesus-2026-12-12) `9,654 kB/s` por sentido (`+16,30%`) |
| **ZX Spectrum Next** | UART interno `#133B`–`#163B`, `9600`–`2000000` | `192 B` | `350 B` | `3 B` | Next físico (`core 3.02.04`, `2 Mbaud`): batería `44/44`, dúplex `5 min`, anillo `80.0 KiB/s`, DMA RX, IM2 `47.06 KiB/s` |
| **AY-3-8912** | Bit-banged puerto A, fijo `9600` (`48K`/`128K`) | `332 B` | `433 B` | `3 B` | Emulación exacta bit/frame (`48K`, `128K`, desvío ±2.5%); prueba física pendiente |

[Referencia de hardware](docs/hardware.es.md) · [English](docs/hardware.md) — modelos ZX y sus relojes fijos, Next KS1–KS3, placas divMMC y UART.

---

## Elige tu configuración

| Tu objetivo | Qué incluir / enlazar | Código + estado | Notas |
|---|---|---|---|
| **Programa en C (`z88dk`: `sccz80`, `sdcc_iy`, `sdcc_ix`)** | [uartzx.h](bindings/z88dk/uartzx.h) + la biblioteca generada con [uartzx_next.lst](bindings/z88dk/uartzx_next.lst), [uartzx_divmmc.lst](bindings/z88dk/uartzx_divmmc.lst) o [uartzx_ay.lst](bindings/z88dk/uartzx_ay.lst) | Desde `+88 B` (divMMC), `+218 B` (Next), `+358 B` (AY) | El enlazador toma solo lo que el programa llama (cifras: `init` + `read` + `write`, `zsdcc`); toda la lógica UART permanece en ASM Z80; ver [bindings C z88dk](bindings/z88dk/README.md) |
| **ASM que se dimensiona solo (`sjasmplus`)** | `src/<backend>_auto.inc` + `src/<backend>_vars.inc` | Núcleo + hojas referenciadas | `IFUSED` ensambla una hoja opcional solo si el programa referencia su punto de entrada; mismos bytes que eligiendo las hojas a mano |
| **ASM portable entre backends** | `src/<backend>.inc` + `src/send.inc` + `src/<backend>_vars.inc` | `191–457 B` + `1–3 B` | Puntos de entrada idénticos en divMMC, Next y AY |
| **Transferencia masiva Next (`2 Mbaud`, RTS/CTS)** | `next_core.inc` + `next_vars.inc` + `next_baud_khz.inc` + `next_baud_2000000.inc` + `next_flow.inc` + `next_write_block.inc` + `next_read_block_now.inc` + RX con `next_dma_block.inc`, o con `ring256_init.inc` + `ring256_read.inc` + `next_ring256_fast.inc` + `ring256_vars.inc` | `+278 B` (DMA) o `+298 B` + `3 B` + anillo `256 B` | Usa TX por CPU. Recoge la cola de DMA con `uart_read_block_now` o lee lotes del anillo con `uart_ring_read`. |
| **Recepción asíncrona en Next con IM2 (`core >= 3.02.00`)** | `next_core.inc` + `next_vars.inc` + `next_read_block_now.inc` + `ring256_init.inc` + `ring256_read.inc` + `next_ring256_fast.inc` + `next_im2_ring.inc` + `ring256_vars.inc` + `next_im2_rx.inc` | `+263 B` + `3 B` + anillo `256 B` | Con RX armada, solo la ISR lee la FIFO. Tras cada `uart_ring_read`, incluso si devuelve cero, llama a [`game_im2_service` bajo DI](examples/next_im2_rx.inc) para detectar errores de trama y rearmar si procede. |
| **Sondeo en Next o Classic** | `GAME_RING_DRAIN` + `GAME_TRY_WRITE` + `game_frame_loop.inc` | `+29 B` | Una vez por cuadro solo para mensajes espaciados. En divMMC / ZX-Uno cada llamada suele mover un byte por sentido. A 2 Mbaud, atiende RX entre cuadros o negocia RTS/CTS. Ver [ejemplo de sondeo](examples/game_frame_loop.inc). |
| **Classic con poca RAM o dúplex intercalado** | `divmmc_fast.inc` + fallo de app (`examples/classic_uart.inc`), añade `divmmc_try_write_fast.inc` en dúplex | `88 B` + `1 B` (`+25 B` dúplex) | [Estándar](examples/divmmc_duplex.inc) (`63 B`). [Dúplex rápido sostenido](examples/divmmc_duplex_shared.inc) (`157 B`). |
| **AY conservando música/ruido** | `ay_init_keep_mixer.inc` antes de `ay_core.inc` | `+43 B` | Preserva bits del mezclador PSG fuera del puerto A |

---

## Instalación

En proyectos mantenidos, fija UartZX como submódulo Git en un commit revisado (ver [guía de dependencia](docs/dependency-integration.md)):

```sh
git submodule add -b main https://github.com/IgnacioMonge/UartZX.git vendor/UartZX
git -C vendor/UartZX checkout --detach 934da08dca98442db2d79745d56c9e54549d6898
git add .gitmodules vendor/UartZX
```

Si prefieres copiar `src/`, mantén su estructura intacta. Con `z88dk-z80asm`, pasa `-IUartZX/src` para resolver los includes anidados; `sjasmplus` los resuelve de forma relativa al archivo que incluye.

---

## Inicio rápido

### Ensamblador (`sjasmplus`)

Este ejemplo en `sjasmplus` envía `AT` en una conexión inactiva y devuelve `CF=1` tras una línea completa `OK\r\n` (ignorando ecos o líneas vacías iniciales). Ajusta el presupuesto de sondeos en `DE` según la velocidad de CPU y el tiempo máximo del ESP:

```asm
start:
    call Uart.uart_init
    call Uart.uart_flush        ; drop whatever the ESP said while booting
    ld hl, command
    call Uart.uart_write_string
    jr c, unconfirmed
    ld hl, reply + 2            ; already at the start of a line
    ld de, 16384                ; total polls, including those that find data
wait:
    call Uart.uart_read         ; preserves HL and DE
    jr nc, next_poll
    cp (hl)
    jr z, matched
    ld hl, reply                ; a new CR can start the next line boundary
    cp (hl)
    jr nz, next_poll
matched:
    inc hl
    ld a, (hl)
    or a
    jr z, confirmed
next_poll:
    dec de
    ld a, d
    or e
    jr nz, wait
unconfirmed:
    or a                        ; CF=0 on timeout or failed TX
    ret
confirmed:
    scf
    ret

command:
    defb "AT", 13, 10, 0
reply:
    defb 13, 10, "OK", 13, 10, 0

    module Uart
    include "UartZX/src/divmmc.inc"
    include "UartZX/src/send.inc"
    include "UartZX/src/divmmc_vars.inc"
    endmodule
```

### Ensamblador (`z88dk-z80asm`)

Los archivos de estado se inicializan a cero, por lo que pueden ubicarse en `bss_user` (RAM):

```asm
    SECTION code_user
    PUBLIC uart_init, uart_read, uart_ready, uart_write, uart_flush
    PUBLIC uart_read_block, uart_write_string, uart_write_block
    INCLUDE "UartZX/src/next.inc"
    INCLUDE "UartZX/src/send.inc"
    SECTION bss_user
    INCLUDE "UartZX/src/next_vars.inc"
```

### C (`z88dk`)

Incluye `bindings/z88dk/uartzx.h`, genera una vez la biblioteca del backend a partir de su lista de módulos (`uartzx_next.lst`, `uartzx_divmmc.lst` o `uartzx_ay.lst`) y enlázala: al binario solo llegan las rutinas que el programa llama.

```sh
# Una vez por backend (next, divmmc o ay); -O deja los objetos fuera de UartZX
z88dk-z80asm -IUartZX/src -IUartZX/bindings/z88dk -Obuild/uartzx \
    -xbuild/uartzx_next.lib @UartZX/bindings/z88dk/uartzx_next.lst

# ZX Spectrum Next (zsdcc, sin IY) o sccz80 (-clib=new)
zcc +zxn -vn -clib=sdcc_iy -IUartZX/bindings/z88dk main.c -Lbuild -luartzx_next -o app -create-app

# Spectrum clásico: divMMC / ZX-Uno (-luartzx_divmmc) o AY (-luartzx_ay)
zcc +zx -vn -clib=sdcc_iy -IUartZX/bindings/z88dk main.c -Lbuild -luartzx_divmmc -o app -create-app
```

Consulta [bindings/z88dk/README.md](bindings/z88dk/README.md) para ver la API C, el anillo alineado a 256 bytes, los tamaños medidos y la compilación en un solo objeto de versiones anteriores (`uartzx_<backend>.asm`).

### Selecciones mínimas compatibles

Para **divMMC / ZX-Uno**:

```asm
    include "UartZX/src/divmmc_core.inc"
    include "UartZX/src/divmmc_vars.inc"
```

En **ZX Spectrum Next**, `uart_init` guarda el modo de vídeo. [`uart_set_baud`](docs/integration.md#next-tx-completion-and-effective-fast-rates) lo reutiliza sin bloquear interrupciones. Ambos núcleos incluyen la tabla de `115200` y `uart_set_divisor` para una entrada ya seleccionada.

```asm
    include "UartZX/src/next_core.inc"
    include "UartZX/src/next_vars.inc"
```

Para **AY-3-8912**:

```asm
    include "UartZX/src/ay_core.inc"
    include "UartZX/src/ay_vars.inc"
```

- **TX rápido mínimo en Classic (entrada en L):** usa `divmmc_fast.inc` (`uart_write_fast`: preserva `E`/`HL`, `0 B` de pila interna TX, `143 T` por byte listo; ver [examples/classic_uart.inc](examples/classic_uart.inc), `88 B` en total). Añade `divmmc_try_write_fast.inc` para RX/TX intercalados ([contrato de flags](docs/integration.md#interleaving-divmmc--zx-uno-rx-and-tx)).
- **Deja elegir al ensamblador (`sjasmplus`):** `include "UartZX/src/<backend>_auto.inc"` en lugar de las selecciones anteriores ensambla el núcleo y solo las hojas opcionales cuyos puntos de entrada referencia el programa (`IFUSED`); añade los mismos `_vars.inc`.
- **No mezcles** un backend completo (`<backend>.inc`) con hojas opcionales que ya incluye.

---

## API y costes

Cada backend ofrece las mismas rutinas básicas (el contrato exacto de registros y T-states figura en la cabecera de cada `_core.inc` y en [docs/design.md](docs/design.md)):

| Rutina | Entrada | Salida |
|---|---|---|
| `uart_init` | — | Driver listo, latches de fallo limpios |
| `uart_read` | — | `CF=1, A=byte`, o `CF=0`: FIFO vacío o bloqueado por error RX |
| `uart_read_raw` | — | Lee ignorando errores RX previos pero capturando nuevos |
| `uart_ready` | — | `CF=1` si `uart_read` devolvería un byte (no destructivo). En AY solo ve un segundo byte ya retenido: sondea con `uart_read` |
| `uart_write` | `A=byte` | `CF=0` enviado, `CF=1` fallido; preserva `A, BC, DE, HL` |
| `uart_flush` | — | Descarta entrada pendiente y limpia errores RX si tiene éxito (`CF=1` por timeout) |
| `uart_read_block` | `HL=buf, B=espacio` | `HL=siguiente, D=espacio libre, CF=1` si lleno |
| `uart_write_string` (`send.inc`) | `HL=texto NUL` | `CF=1, HL` en el byte no enviado si falla |
| `uart_write_block` (`send.inc`) | `HL=datos, BC=long.` | `CF=1, HL, BC` en el byte no enviado si falla |

### Costes opcionales

Cada hoja opcional suma los bytes indicados y **0 B** de RAM adicional salvo indicación (`ring256_vars.inc` añade `3 B` más un búfer de `256 B` alineado a página en tu aplicación). Las constantes no emiten código.

| Include / punto de entrada | divMMC | Next | AY | Propósito |
|---|---:|---:|---:|---|
| `divmmc_write.inc` / `uart_write` | `12 B` | — | — | Wrapper con entrada en `A` sobre `uart_write_fast` |
| `divmmc_tx_fail.inc` / `uart_tx_fail` | `7 B` | — | — | Latch por defecto `uart_tx_failed = 1` |
| `divmmc_try_write_fast.inc` / `uart_try_write_fast` | `25 B` | — | — | Intento TX no bloqueante + aviso de RX pendiente |
| `<backend>_ready.inc` / `uart_ready` | `12 B` | `19 B` | `11 B` | Comprobación RX no destructiva |
| `<backend>_flush.inc` / `uart_flush` | `12 B` | `51 B` | `36 B` | Vaciado completo + recuperación de errores RX |
| `<backend>_read_block.inc` / `uart_read_block` | `66 B` | `57 B` | `11 B` | Lectura de bloque acotada |
| `send.inc` (`send_string` `10 B` + `send_block` `14 B`) | `24 B` | `24 B` | `24 B` | Envío portátil de cadenas y bloques |
| `ring256.inc` + `ring256_vars.inc` | `113 B + 3 B` | `113 B + 3 B` | `113 B + 3 B` | Anillo no bloqueante de 255 bytes; cada rutina es también una hoja: `ring256_init.inc` `11 B`, `_used` `9 B`, `_free` `10 B`, `_push` `20 B`, `_pop` `17 B`, `_drain` `46 B` |
| `ring256_read.inc` / `uart_ring_read` | `42 B` | `42 B` | `42 B` | Copia hasta `B` bytes en cola fuera del anillo en una llamada (`21 T/byte`) |
| `next_ring256_fast.inc` / `uart_ring_drain_fast` | — | `55 B` | — | Drenaje rápido por tramos contiguos FIFO -> anillo |
| `next_dma_block.inc` / `uart_dma_read_block` | — | `88 B` | — | Ráfagas RX `zxnDMA` (`384 B` si `RX_NEAR_FULL`; solo RX) |
| `next_im2_ring.inc` / `uart_im2_*` | — | `71 B` | — | ISR Hardware IM2 UART0 RX con Early-RETI (`core >= 3.02.00`) |
| `next_read_block_now.inc` / `uart_read_block_now` | — | `30 B` | — | Drena hasta `B` bytes y retorna en el primer FIFO vacío |
| `next_read_near_full.inc` / `uart_read_near_full` | — | `34 B` | — | Ráfaga solo CPU (`<= 256 B` si `RX_NEAR_FULL`, `34 T/byte` modelo, sin `DI`/`0x6B`) |
| `next_write_block.inc` / `uart_write_block_fast` | — | `80 B` | — | TX rápido de bloque por CPU ([`117 T`](docs/design.md#block-and-ring-costs) por par con espacio en la FIFO, sin wait states) |
| `next_try_write.inc` / `uart_try_write` | — | `32 B` | — | Sondeo TX único no bloqueante |
| `next_flush_budget.inc` / `uart_flush_budget` | — | `51 B` | — | Vaciado de recuperación acotado por muestras |
| `next_tx_idle.inc` / `uart_tx_idle` | — | `18 B` | — | Consulta fin del registro de desplazamiento TX |
| `next_reset.inc` / `uart_esp_reset_*` | — | `23 B` | — | Assert/release de reset ESP preservando IFF |
| `next_esp_reset.inc` | — | `31 B` | — | Reset ESP clásico con espera por frames |
| `next_flow.inc` / `uart_flow_enable`, `_disable` | — | `32 B` | — | Control RTS/CTS hardware (tras verificar placa/core) |
| `next_baud_khz.inc` | — | `32 B` | — | Tasas reales `AT+UART_CUR` indexadas por `NextReg 0x11 & 7` |
| `next_baud_*.inc` (`9600`/`19200`/`38400`/`57600`/`230400`/`460800`/`576000`/`921600`/`1152000`/`2000000`) | — | `16 B` c/u | — | Tablas opcionales de baudios (`115200` va en `next_core.inc`) |
| `ay_init_keep_mixer.inc` / `uart_init_keep_mixer` | — | — | `43 B` | Conserva bits de tono/ruido del AY |
| `ay_speed.inc` / `uart_esp_set_9600` | — | — | `87 B` | Fija persistentemente en flash del ESP `9600,8,1,0,2` (`6.4 ms` sin interrupciones) |

| Configuración total (código + estado) | divMMC | Next | AY |
|---|---:|---:|---:|
| Núcleo mínimo compatible | `77 + 1 B` | `192 + 3 B` | `332 + 3 B` |
| Núcleo divMMC sin escritura bloqueante (`divmmc_core_try.inc` + `divmmc_try_write_fast.inc`) | `59 + 1 B` | — | — |
| Núcleo Next sin escritura bloqueante (`next_core_try.inc` + `next_try_write.inc`) | — | `175 + 3 B` | — |
| Completo compatible (`<backend>.inc`) | `167 + 1 B` | `350 + 3 B` | `433 + 3 B` |
| Completo + `send.inc` + todas las hojas/tablas/velocidad, sin anillo, DMA ni IM2 | `216 + 1 B` | `843 + 3 B` | `544 + 3 B` |
| Lo mismo con las hojas del anillo, DMA e IM2 (más el búfer de `256 B`) | `371 + 4 B` | `1212 + 6 B` | `699 + 6 B` |

### Contratos y límites por backend

- **Portabilidad del fuente:** `src/` usa solo sintaxis compartida por `sjasmplus` y `z88dk-z80asm` (sin etiquetas locales, macros, secciones ni `#`); solo los selectores `*_auto.inc` son exclusivos de `sjasmplus` (`IFUSED`). Ninguna rutina usa `IX` ni `IY`; solo AY usa `EXX`/`AF'`.
- **divMMC / ZX-Uno:** receptor de 1 byte; el ESP **debe** tener CTS activo (`AT+UART_CUR=115200,8,1,0,2`). Cualquier ISR que toque `#FC3B` debe restaurar el índice previo.
- **ZX Spectrum Next:** los errores de trama u overflow detienen `uart_read` hasta que `uart_flush`/`uart_flush_budget` completen `2048` muestras con FIFO vacío. `uart_write_block` no atiende RX al enviar: sigue [docs/integration.md#simultaneous-next-rx-and-tx](docs/integration.md#simultaneous-next-rx-and-tx) o negocia RTS/CTS ([examples/next_flow_uart.inc](examples/next_flow_uart.inc)).
- **Restricciones hardware Next (`core 3.02.04` verificado):**
  - **Sin `zxnDMA` TX:** escribir con DMA en el puerto `0x133B` reenvía bytes antiguos de la BRAM del FIFO TX; usa siempre `uart_write_block_fast` (o `uart_write`).
  - **Hardware IM2 Early-RETI:** `next_im2_ring.inc` ejecuta `RETI` (`uart_im2_early_reti`) bajo `DI` antes de drenar para limpiar `im2_int_req` sin ventana ciega a `2 Mbaud`. Como Early-RETI suelta `o_dma_int` en cualquier copia `zxnDMA` interrumpible vía `NextReg 0xCE` (incluidas copias memoria-a-memoria), acota las ráfagas DMA al margen del FIFO RX sin control de flujo y nunca mezcles IM2 UART0 con DMA UART0. Al armar/rearmar `NextReg 0xC6` bajo `DI`, habilítalo **antes** de drenar bytes residuales y comprueba tanto `CF=1` (anillo lleno) como `uart_rx_errors != 0`.
- **AY-3-8912:** corre con interrupciones desactivadas y retorna con `EI`. Código y pila deben residir en memoria sin contención.

---

## Solución de problemas

- **Las lecturas se bloquean tras una ráfaga en Next:** hay un error de overflow o trama en `uart_rx_errors`. Llama a `uart_flush` o `uart_flush_budget` (o `uart_init`); `uart_read` bloquea streams dañados adrede hasta limpiar el error.
- **DMA TX envía basura o repite paquetes previos en Next:** limitación real del silicio `3.02.04` en `zxnDMA -> 0x133B`. Sustituye DMA TX por `uart_write_block_fast` o `uart_write`.
- **Hardware IM2 deja de disparar tras el primer paquete o se cuelga al rearmar:** habilita `NextReg 0xC6` **antes** de drenar bytes residuales, no quites `uart_im2_early_reti` y verifica tanto `uart_rx_errors != 0` (enmascara RX y ejecuta `uart_flush`) como `CF=1` al rearmar.
- **TX parece listo o llegan bytes basura en 48K Classic (`divMMC`):** un puerto `#FC3B`/`#FD3B` sin ESP conectado deja flotar bytes de pantalla/atributos. Acota las esperas iniciales y exige una línea completa `OK\r\n`.
- **Tramas corruptas a 9600 baudios en AY:** comprueba que no haya interrupciones reteniendo lecturas, que código y pila estén en RAM sin contención y que el ESP ya esté configurado a `9600,8,1,0,2` (`uart_esp_set_9600` graba la flash del ESP).

---

## Pruebas y verificación en hardware

Ejecuta toda la suite automatizada (requiere `sjasmplus`, `z88dk-z80asm` y `z80==1.2.0`; `zcc` para bindings C):

```sh
python -m unittest discover tests
```

Informes y sondas de hardware real:
- [Comparativa hardware divMMC](docs/divmmc-ab.md) (`48` vs `95` frames a `3.5 MHz`). [Sondeo de estado, 3 de diciembre](docs/divmmc-ab.md#status-polling-comparison-2026-12-03) (`48`/`48`). [Bucle compacto y rápido](docs/divmmc-ab.md#fast-duplex-on-divtiesus-2026-12-12) (`8,301` → `9,654 kB/s` por sentido).
- [Sonda de telemetría Next](docs/next-probe.md) y [batería en un lanzamiento](docs/next-batch.md) (`44/44` casos + `5 min` dúplex a `115200` y `2 Mbaud`).
- [CHANGELOG.md](CHANGELOG.md) con las mediciones por revisión, incluyendo Fase 2/3 en Next `3.02.04` (`80.0 KiB/s` `ring256`, `zxnDMA` RX, IM2 Early-RETI `3/3`).

---

## Estructura del repositorio y origen

| Ruta | Función |
|---|---|
| `src/` | Núcleos Z80, hojas opcionales, includes autodimensionados `*_auto.inc`, tablas de baudios y variables `*_vars.inc` |
| [bindings/z88dk/](bindings/z88dk/README.md) | Cabecera `uartzx.h`, listas de módulos `uartzx_<backend>.lst` para bibliotecas que enlazan solo lo llamado, y wrappers de objeto único `uartzx_<backend>.asm` (`sccz80`, `zsdcc`) |
| `examples/` | [classic_uart.inc](examples/classic_uart.inc), [divmmc_duplex.inc](examples/divmmc_duplex.inc), [divmmc_duplex_shared.inc](examples/divmmc_duplex_shared.inc), [next_flow_uart.inc](examples/next_flow_uart.inc), [next_im2_rx.inc](examples/next_im2_rx.inc), [game_frame_loop.inc](examples/game_frame_loop.inc), [receive_once.inc](examples/receive_once.inc), fuentes de sondas |
| `docs/` | [design.md](docs/design.md), [integration.md](docs/integration.md), [dependency-integration.md](docs/dependency-integration.md), [baseline-review.md](docs/baseline-review.md), [sources.md](docs/sources.md), [external-comparisons.md](docs/external-comparisons.md), informes hardware |
| `tools/` | `compare_ports.py` (regresiones por puerto/T-state), `next_probe.py` (colector NEX) |
| `tests/` | Paridad entre ensambladores, modelos UART basados en HDL, temporización de interrupciones, bindings C, modularidad y README |
| [CHANGELOG.md](CHANGELOG.md) | Historial de versiones y pruebas hardware |

UartZX unifica los drivers UART de [NetManZX](https://github.com/IgnacioMonge/NetManZX) (derivado de [netman-zx](https://github.com/nihirash/netman-zx) de Alex Nihirash), [BridgeZX](https://github.com/IgnacioMonge/BridgeZX), [SpecTalkZX](https://github.com/IgnacioMonge/spectalkzx), [BitStream](https://github.com/IgnacioMonge/BitStream) y NetChessZX, contrastados con el HDL publicado de [ZX-Uno](https://github.com/mcleod-ideafix/zxuno_spectrum_core), [divTIESUS](https://github.com/anarsoul/divtiesus_maple) y [ZX Spectrum Next](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA).

---

## Licencia

[MIT](LICENSE): úsalo, modifícalo y distribúyelo en proyectos comerciales o libres manteniendo el aviso de copyright.

Una excepción a revisar antes de depender de ello: el código de recepción temporizada en `src/ay_core.inc` procede de [netman-zx](https://github.com/nihirash/netman-zx) de Alex Nihirash, a través de NetManZX. Sus bucles de espera de bit de start, confirmación y espera de segundo byte siguen casi intactos, y los bucles de envío/muestreo reescritos el 2026-11-22 reproducen exactamente su temporización T-state a T-state, por lo que continúan siendo derivados suyos. `netman-zx` no publica archivo de licencia (verificado el 2026-11-16 en el commit `9cd6173`), y no consta en este repositorio licencia ni permiso expreso de su autor para ese código.
