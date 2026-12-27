# Hardware de UartZX

[English](hardware.md) · **Español** · [ZX clásico](#zx-clásico) · [Spectrum Next](#spectrum-next) · [divMMC](#divmmc) · [Antes de medir](#antes-de-medir)

**Identifica el ordenador y la interfaz por separado.** El ZX Spectrum de serie
tiene reloj fijo. En UartZX, la matriz de CPU de 3,5, 7, 14 y 28 MHz corresponde
al Next. Una tarjeta divMMC identifica la interfaz de almacenamiento. Para
elegir el driver hay que identificar también el puerto serie.

| Equipo y periférico instalado | Driver y velocidad inicial | Dato que manda |
|---|---|---|
| ZX con divTIESUS Maple equipado con la UART compatible con ZX-Uno | `divmmc`, 115200 baudios fijos | Reloj del periférico y CTS del ESP |
| ZX con interfaz de almacenamiento divMMC sin UART | Ningún driver serie por la tarjeta sola | Buscar una interfaz adicional |
| ZX con puerto A del AY y adaptador compatible para el ESP | `ay`, 9600 por defecto | Reloj de la CPU, contención y cableado |
| Next con ESP en UART0 | `next`, 115200 tras `uart_init` | Placa, core, registro `#11` y configuración del ESP |

## ZX clásico

**3,5 MHz es el valor nominal de Classic.** Los modelos PAL de 128K tienen
un reloj fijo ligeramente distinto. Seleccionar BASIC 48 en un 128K conserva
el reloj y la temporización de vídeo de la placa. El cristal de la ULA del
48K es de 14 MHz. La CPU recibe el reloj dividido y la ULA puede detenerla
durante accesos compartidos. [Manual de servicio del ZX Spectrum](https://spectrumforeveryone.com/wp-content/uploads/2017/08/ZX-Spectrum-Service-Manual.pdf) ·
[Manual del +3, hardware](https://worldofspectrum.org/ZXSpectrum128%2B3Manual/chapter8pt30.html)

| Perfil de referencia | CPU fija | T/línea × líneas | T/cuadro | T/byte a 115200, 8N1 |
|---|---:|---:|---:|---:|
| PAL 16K, 48K y Spectrum+ | 3,5000 MHz | 224 × 312 | 69888 | 303,82 |
| PAL 128K, +2 gris | ≈3,5469 MHz | 228 × 311 | 70908 | 307,89 |
| PAL +2A, +2B, +3 y +3B | ≈3,5469 MHz | 228 × 311 | 70908 | 307,89 |
| 48K NTSC, perfil de emulación | 3,5275 MHz | 224 × 264 | 59136 | 306,21 |

Los valores de referencia de [libspectrum](https://github.com/fuse-emulator/libspectrum/blob/master/timings.c) equivalen a unos
50,08 y 50,02 cuadros/s en PAL. Un T es un ciclo de CPU. En 8N1 cada byte
ocupa 10 bits, de modo que `T/byte = 10 × Hz_CPU / baudios`. El resultado
es el tiempo ideal en el cable. La latencia de servicio incluye además el
sondeo, las esperas, las interrupciones y el control de flujo.

### Modelos, placas y memoria

| Familia | Qué identifica la variante | Consecuencia para el programa |
|---|---|---|
| Spectrum 16K/48K, Issues 1 y 2 | 16 KiB de ROM. En Issue 1 los 32 KiB adicionales van en una placa auxiliar. Issue 2 permite montarlos en la placa base. | Con 16 KiB solo hay RAM en `#4000–#7FFF`. Un ejemplo que exige `#8000` o una instantánea de 48K requiere ampliación. |
| 48K y Spectrum+, Issues 3, 3B, 4A, 4B, 4S, 5 y 6A | Distintas ULA, circuitos de vídeo y lógica de RAM. El + cambia la carcasa y el teclado. Hay placas compartidas entre ambos formatos. | Con 48 KiB, `#8000–#FFFF` queda fuera de la contención de pantalla. No hay AY de serie. |
| Spectrum 128 original, «Toastrack» | Versiones españolas 2 y 2-1, 6K, 6U y 9G. 128 KiB de RAM, 32 KiB de ROM, AY, RGB, RS-232/MIDI y teclado numérico externo opcional. | `#7FFD` selecciona el banco superior, la pantalla, la ROM y el bloqueo de paginación. Contención en bancos 1, 3, 5 y 7. |
| +2 gris | Z70500/0500 y Z70700. Casete integrado y dos conectores de joystick Sinclair. | Misma familia de paginación y contención que el 128 original. |
| +2A / +2B negros | Z70830 en algunos +2A y Z70833 en +2A/+2B. Casete, ASIC de Amstrad y 64 KiB de ROM. | Añaden `#1FFD` y configuraciones de 64 KiB de RAM. Contención en bancos 4–7. |
| +3 / +3B | Z70830 y Z70835. Disquetera de 3 pulgadas, controlador de disco, +3DOS y 64 KiB de ROM. | Misma familia de memoria que el +2A. El sistema y las operaciones de disco pueden cambiar el mapa. |

Para reconocer la placa, compara la serigrafía con las [fotografías por revisión](https://www.spectrumforeveryone.com/technical/zx-spectrum-models/)
y los [esquemas originales](https://spectrumforeveryone.com/technical/zx-spectrum-pcb-schematics-layout/). Para los conectores y las variantes
regionales consulta los [manuales del 128](https://worldofspectrum.net/pub/sinclair/technical-docs/ZXSpectrum128K_TechnicalManual.pdf) y [del +2B/+3B](https://worldofspectrum.net/pub/sinclair/technical-docs/ZXSpectrum128%2B2b-%2B3b_ServiceManual.pdf).
El [sistema +3e](https://worldofspectrum.org/zxplus3e/whatis.html) es una modificación de ROM para almacenamiento.
Anota por separado la ROM, el idioma y la placa.

**Dos detalles de contención afectan al puerto serie.**

- En el mapa normal de 128K, `#4000` corresponde al banco 5, `#8000` al 2 y
  `#C000` al banco seleccionado. Las pantallas están en los bancos 5 y 7.
  El manual inicial del 128 agrupa los bancos 4–7 como compartidos. Para
  el 128 y el +2 gris usa los impares, según el [modelo 128/+2 de Fuse](https://github.com/fuse-emulator/fuse/blob/master/machines/spec128.c).
  El [modelo +2A/+3](https://github.com/fuse-emulator/fuse/blob/master/machines/specplus3.c) aplica 4–7 y cambia las esperas de E/S.
- Para [el driver AY](../src/ay_core.inc), sitúa código, datos y pila en
  `#8000–#BFFF` en el mapa normal. En 128/+2 gris deja también un banco sin
  contención en `#C000`, pues puede retrasarse el acceso a `#FFFD`. La rutina
  comparte el mezclador R7 y el puerto A R14 del AY (`#FFFD`/`#BFFD`).
  La CPU genera los bits por software, sin FIFO. A 9600 baudios dispone de
  364,6 o 369,5 T/bit en los dos perfiles PAL. El ESP debe respetar CTS.
  Coordina el sonido y las interrupciones con [el contrato del driver](design.md).
- La [orden de velocidad](../src/ay_speed.inc) opcional escribe el puerto de
  datos del AY en `#BEFD` y baja hasta `#B5FD`. El [128 decodifica solo A15, A14 y A1](https://worldofspectrum.org/faq/reference/ports.htm)
  para ese puerto, y [Fuse 1.5.7](https://sources.debian.org/src/fuse-emulator/1.5.7%2Bdfsg1-4/peripherals/ay.c) da al +3 la
  misma máscara (`#C002`). Son fuentes publicadas, no una medida: comprueba
  cualquier periférico que ocupe una de esas direcciones.

El vídeo clásico usa 256 × 192 píxeles, atributos por celda de 8 × 8 y
6912 bytes por pantalla. La ULA atiende teclado, cinta y sonido del altavoz
a través de `#FE`. El puerto serie del 128 y derivados comparte el AY con
el sonido. Comprueba el adaptador y sus señales antes de usarlo con un ESP.

**Variantes que requieren perfil propio.** El [Inves Spectrum+](https://trastero.speccy.org/cosas/manuales/Manual_Inves%2B.pdf)
integra joystick y puede interferir con otro Kempston. El Timex TC2048 y
el TC2068 PAL usan SCLD. El [TS2068 NTSC](https://www.retromaniek.pl/wp-content/uploads/2019/09/Timex-Sinclair-2068-Technical-Manual-best.pdf) tiene mapa y puertos
propios. Distingue igualmente los clones, aceleradoras y cores FPGA como
ZX-Uno. Compartir instrucciones Z80 o una UART compatible no fija el reloj,
la contención ni el mapa de memoria.

## Spectrum Next

El nombre comercial de una campaña y el número de la placa siguen series
distintas. Lee el nibble bajo de NextReg `#0F`. El identificador de máquina
`#00`, la versión del core `#01` y `#0E` y el modo de compatibilidad `#03`
describen cosas distintas. [Identificadores de SpecNext](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/nextreg.txt#L216-223) ·
[Correspondencia de las campañas](https://www.specnext.com/latestdistro/)

| Campaña o revisión | PCB / ID | FPGA y flash | Memoria física y almacenamiento | Control de flujo del ESP |
|---|---|---|---|---|
| TBBlue y primeros prototipos | TBBlue 1.2, Issue 0 y 1 | Diseños de desarrollo | El diseño inicial tenía 512 KiB, VGA/RGB y un joystick | Identificar el prototipo antes de usarlo |
| KS1, incluidos los kits de placa | Issue 2 / `0` | Spartan-6 XC6SLX16, 128 Mbit | 1 MiB ampliable a 2 MiB. SD, con ampliaciones de doble lector | [Issue 2](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_top_issue2.vhd#L2385-2389) carece de las dos líneas de control de las revisiones posteriores |
| Revisión registrada por el core | Issue 3 / `1` | Spartan-6 XC6SLX16, 128 Mbit | Verificar la placa concreta | UartZX omite las pruebas con flujo para este ID |
| KS2, comercializado como Issue 2 | Issue 4 / `2` | Artix-7 XC7A15T, 256 Mbit | [2 MiB de SRAM](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_top_issue4.vhd#L45-52) en un chip. Lector SD | [Pines de Issue 4](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_pins_issue4.xdc#L636-640). Hay prueba física en UartZX |
| KS3, comercializado como Issue 3 | Issue 5 / `3` | Artix-7 XC7A35T, 256 Mbit | [4 MiB de SRAM](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_top_issue5.vhd#L45-52). SD interna y externa | [Pines de Issue 5](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_pins_issue5.xdc#L670-674). Falta prueba física en UartZX |

**KS2 y KS3.** [KS2 incorporó un único chip de RAM y un módulo Wi-Fi blindado](https://specnext.dev/blog/2023/03/06/kickstarter-2-ramblings/).
El diseño de KS3 añade un bit de dirección de SRAM y amplía
el acceso en modo de configuración. El [core 3.02.03](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext.vhd#L1644-1660)
mantiene el mapa normal de 2 MiB. Con 256 KiB reservados para ROM, divMMC y
otras funciones, [NextZXOS muestra](https://explorer.specnext.dev/documentation/manual/rev3/page/248) 1792 KiB para ese mapa y 768 KiB
para 1 MiB. Comprueba los bancos libres antes de asignar buffers. La
[campaña KS3](https://www.kickstarter.com/projects/spectrumnext/zx-spectrum-next-issue-3-0/faqs) también especifica más colores por VGA y señales de
disco +3 en el bus de expansión. Para un disco físico hace falta la interfaz
correspondiente.

**Equipo instalado.** Distingue placa suelta, ordenador montado y
[Accelerated](https://www.specnext.com/product/zx-spectrum-next-accelerated-computer/). Anota la RAM, el módulo Wi-Fi/ESP y su firmware,
el reloj de tiempo real y el coprocesador Raspberry Pi si está montado.
La Raspberry Pi usa UART1. La aceleración del Z80N se selecciona en la
FPGA y funciona sin Raspberry Pi. [Características y evolución del Next](https://www.specnext.com/about/)

### Recursos del core

| Recurso | Qué comprobar |
|---|---|
| CPU y memoria | Z80N con instrucciones adicionales. `#50–#57` controlan ocho ventanas MMU de 8 KiB. La paginación clásica también modifica el mapa. Mantén visibles el código, la pila, las tablas y los buffers durante toda la operación. |
| Vídeo | ULA y Timex, Layer 2 de 256 × 192 y 320 × 256 a 8 bits o 640 × 256 a 4 bits, tilemap de 40 × 32 u 80 × 32 y hasta [128 sprites](https://www.specnext.com/sprites/). Paleta de 512 colores. Salidas VGA/RGB y digital compatible con HDMI. |
| Audio y periféricos | Tres AY compatibles y DAC, dos puertos DB9, PS/2, cinta y expansión. Comprueba las redirecciones de joystick y GPIO antes de acceder al ESP o al Pi. |
| Transferencias | El DMA comparte el bus. [System/Next 26.11a](https://www.specnext.com/latestdistro/) documenta el core 3.03.03 con modo de 28 MHz sin esperas y zxnDDMA. Registra el core y el modo real al medir. Los resultados de 3.02.04 solo cubren esa configuración. |

[Registros del core](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/nextreg.txt) · [Implementación de Layer 2](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext.vhd#L4194) · [Mapa de memoria](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext.vhd#L2916-2931)

### CPU, vídeo y baudios

Los puertos `#243B` y `#253B` seleccionan y acceden al NextReg. Si una ISR
los usa, debe restaurar el selector. Distingue estos tres ajustes.

| NextReg | Lectura correcta | Uso |
|---|---|---|
| `#07` | Bits 1–0 solicitados, 5–4 activos. Valores 0, 1, 2, 3 para 3,5, 7, 14 y 28 MHz nominales | Presupuesto de CPU. Comprueba también contención, esperas y DMA. |
| `#05` | Bit 2 a 0 para 50 Hz o a 1 para 60 Hz. Pentagon fuerza 50 Hz. | Cadencia de cuadros y plazos basados en interrupciones |
| `#11` | Bits 2–0 del modo de vídeo | Índice de las tablas UART. La velocidad efectiva es `Fsys / divisor`. |

**Usa la lectura real de `#11` incluso con HDMI.** El ejemplo de
[`ports.txt`](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/ports.txt#L415-419) asocia HDMI a 27 MHz. En el
[HDL de 3.02.03](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext.vhd#L5208-5217) escribir el modo 7 durante
la configuración selecciona el 0. [Los modos 0 y 1 admiten HDMI](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/nextreg.txt#L237-249).
UartZX conserva el índice 7 para compatibilidad. Forzar el divisor 234
con un reloj de 28 MHz daría unos 119658 baudios en lugar de los 115226
que da el divisor 243.

| `#11 & 7` | Fsys (Hz) | Divisor 115200 | Divisor 2000000 | Baudios efectivos para 2000000 |
|---:|---:|---:|---:|---:|
| 0 | 28000000 | 243 | 14 | 2000000 |
| 1 | 28571429 | 248 | 14 | 2040816 |
| 2 | 29464286 | 256 | 15 | 1964286 |
| 3 | 30000000 | 260 | 15 | 2000000 |
| 4 | 31000000 | 269 | 16 | 1937500 |
| 5 | 32000000 | 278 | 16 | 2000000 |
| 6 | 33000000 | 286 | 17 | 1941176 |
| 7 | 27000000 | 234 | 14 | 1928571 |

[`uart_init`](../src/next_core.inc) guarda el índice en RAM y programa
115200, 8N1 y flujo desactivado. Con el índice guardado, `uart_set_baud`
hace tres escrituras en 163 T del modelo y enmascara interrupciones durante
**0 T**. La inicialización y el primer uso con estado a cero protegen la
lectura durante 46 T. Inicializa antes de habilitar interrupciones. Tras
reconfigurar la máquina, vuelve a inicializar con la comunicación detenida.
[Divisores para 2 Mbaud](../src/next_baud_2000000.inc) · [Cambio de velocidad y negociación con el ESP](integration.md#next-tx-completion-and-effective-fast-rates)

### UART y líneas de control

- `#133B` lee estado y escribe TX. `#143B` lee RX y programa el divisor.
  `#153B` selecciona ESP o Pi y controla los bits altos del divisor.
  `#163B` configura trama y flujo. El bit 7 vacía las FIFO y el 5 activa
  el control de flujo. NextReg `#02` bit 7 reinicia el ESP y el bus externo.
- La [UART del core](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/serial/uart.vhd) tiene FIFO de 512 bytes RX
  y 64 TX. Leer estado borra los indicadores de desbordamiento y error de
  trama o paridad (bits 2 y 6). Consérvalos. A 2 Mbaud 8N1, 512 bytes
  llenan una FIFO vacía en 2,56 ms si el emisor continúa sin pausa.
- El texto de `ports.txt` menciona solo Issue 4. Los diseños de
  [Issue 4](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_top_issue4.vhd#L2277-2278) e
  [Issue 5](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_top_issue5.vhd#L2461-2462) conectan ambos
  sentidos de control. La [sonda](../examples/next_probe.asm) acepta los
  ID 2 y 3. Antes de activar el flujo confirma el cableado, el firmware
  y la negociación RTS/CTS. Deja el flujo desactivado si faltan datos.
- La [prueba física](next-probe.md#observed-hardware-run-2026-11-17)
  registró `0F=02`, `01=32`, `0E=04` y `11=00`, es decir, KS2, core
  3.02.04 y modo 0. Tras diez cuadros de pausa llegaron 4096/4096 bytes
  con flujo a 115200 y 2000000. Sin flujo hubo desbordamiento. Este
  resultado confirma el frenado de RX en esa máquina.

### Wait states a 28 MHz y presupuesto RX a 2 Mbaud

Mantén separados los tiempos teóricos de cable, los T-states del modelo Z80
sin esperas, el cálculo con wait states del core y las medidas físicas:

- **Tiempo teórico de cable (8N1):** `10 × Fsys / baudios` equivale a
  **140 T/byte** nominales a 28 MHz (`#11 = 0`, divisor `14`) y 2 Mbaud
  (`10 × divisor` = 140–170 T/byte en `#11 = 0..7`). Bajo tráfico continuo
  sin control de flujo, la FIFO RX de 512 bytes se llena en 71.680 T
  (2,56 ms a 28 MHz).
- **Regla de wait states a 28 MHz (verificada en el HDL del core 3.02.03 `b047011`):**
  En [`zxnext.vhd`](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext.vhd#L3169-3181),
  [`t80n.vhd`](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/cpu/t80n.vhd#L1741)
  y [`zxnext_top_issue4.vhd`](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/src/zxnext_top_issue4.vhd#L1104-1115),
  las lecturas de SRAM usan el periodo completo de 28 MHz mientras que las
  escrituras usan el reloj 5×28 MHz. La línea 3175 de `zxnext.vhd` inserta
  **+1 wait state (+1 T)** en **cada ciclo de lectura de memoria**
  (`cpu_rd_n = '0'`) a `cpu_speed = "11"` (28 MHz) hacia SRAM externa o BRAM
  del banco 5 — abarcando tanto lecturas M1 de opcode (`+2 T` en prefijos
  `ED`/`CB`/`DD`/`FD`) como lecturas no-M1 de operandos/datos (la línea 3174
  comentada limitaba la espera a M1 o DMA). Las escrituras, los ciclos de E/S
  y las lecturas en los primeros 8 KiB del banco 7 BRAM no activan `sram_wait_n`.
- **Salvedad de core:** Las pruebas físicas de UartZX usaron core `3.02.04`
  (misma familia 3.02.x; RTL no etiquetado aparte en `b047011`). El core
  `3.03.03` documenta un modo de 28 MHz sin esperas (no presente en `b047011`).
  Registra siempre el core y el modo activos al medir.
- **Por qué un bucle inline byte a byte desborda sin RTS/CTS:** En un bucle
  que sondea estado, lee RX, escribe en RAM y realiza trabajo extra por byte
  (p. ej. un cálculo CRC inline con tabla o por bits), cada fetch de
  instrucción, prefijo, inmediato y lectura de tabla en SRAM o banco 5 suma
  `+1 T` en core 3.02.03 (~20–25 % sobre el modelo sin esperas). Un bucle de
  115–125 T/byte de modelo supera el límite de 140 T/byte del cable al contar
  wait states (el CRC bit a bit ya lo supera antes de esperas) y desborda la
  FIFO de 512 B (`UART_RX_OVERFLOW`, `0x04`). Desacopla el drenaje en ráfaga
  a RAM del CRC/parseo, o habilita RTS/CTS verificado en Issue 4/5.

| Rutina (hoja) | Código | T/B modelo | T/B calc. 28 MHz (3.02.03) | `DI` / `0x6B` | Validación |
|---|---:|---:|---:|---|---|
| `uart_read_block_now` (`next_read_block_now.inc`) | 30 B | 64 | 78 (`64 + 14` lecturas) | No / No | Solo modelo (reescritura 30 B posterior a prueba HW 2026-12-01) |
| `uart_read_near_full` (`next_read_near_full.inc`) | 34 B | 34 | 41 (`34 + 7` lecturas) | No / No | Solo modelo (pendiente Next físico) |
| `uart_dma_read_block` (`next_dma_block.inc`) | 88 B | 529–542 prep. | 6 bus (`dma.vhd` 3+3) + prep. | Sí / Sí | Cuerpo 1.0.0 (`123 B`) verificado en 3.02.04; reescritura 88 B solo modelo |

La hoja de DMA programa el puerto `#6B` con `OTIR`, que deja su cuenta en el
byte alto de la dirección. [`ports.txt`](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA/-/blob/b047011d82bf3086f2b7db76451c6254506f5fe8/cores/zxnext/ports.txt) decodifica solo el
byte bajo de ese puerto (`XXXX XXXX 0110 1011`).

## divMMC

**Almacenamiento, firmware y puerto serie son capas distintas.** La interfaz
divMMC ofrece acceso a tarjetas SD/MMC por SPI y paginación de memoria.
divIDE usa almacenamiento IDE. [esxDOS](https://esxdos.org/index.html) proporciona comandos,
acceso a ficheros y un navegador NMI en equipos compatibles. La SD integrada
del Next y su UART interna se controlan por separado.

| Implementación | Qué aporta | Qué comprobar |
|---|---|---|
| DivMMC EnJOY! [mini](https://www.bytedelight.com/wp-content/uploads/2017/02/DivMMC-EnJOY-mini-Manual.pdf) y [PRO ONE](https://www.bytedelight.com/wp-content/uploads/2020/06/DivMMC-EnJOY-PRO-ONE-Manual.pdf) | La mini documentada incorpora 128 KiB y carece de joystick. La PRO ONE tiene dos lectores SD, dos puertos de joystick y paso de bus. | NMI, reset, selección de modelo y posibles conflictos Kempston. La funcionalidad SD por sí sola no acredita una UART. |
| [divMMC Future](https://www.tfw8b.com/divmmc-future-guide/) | SD, configuración automática, Kempston y menú de esxDOS | Con la tarjeta activa incluso un 128K arranca en modo 48K. Su reloj de CPU sigue fijo. |
| [DivTIESUS original](https://github.com/mcleod-ideafix/divtiesus) | EEPROM de 8 KiB, RAM de 128 KiB, detección de modelo, paso de bus y opción Soft +3E | Distinguir la placa y la versión de su lógica programable |
| [DivTIESUS Maple](https://github.com/anarsoul/divtiesus_maple/blob/77932b8/README.md) | EEPROM de 8 KiB, SRAM de 128 o 512 KiB, Kempston y UART compatible con ZX-Uno opcionales | Confirmar que están montados el ESP y la UART y que el reloj de la placa coincide con el diseño del CPLD |
| Next | Almacenamiento compatible con divMMC y 128 KiB dedicados en el mapa del core | Usar el driver Next para su ESP integrado |

**Mapa de la Maple.** En el [CPLD de referencia](https://github.com/anarsoul/divtiesus_maple/blob/77932b8/cpld/divmmc_mcleod.v)
`#E7` selecciona el dispositivo SPI y `#EB` transfiere datos. En `#E3`,
`CONMEM` (bit 7) fuerza la EEPROM en `#0000–#1FFF` y el banco de SRAM
seleccionado en `#2000–#3FFF`. Los bits 5–0 eligen páginas de 8 KiB
según la RAM instalada. `MAPRAM` (bit 6) queda enclavado y permite mapear
la página 3 como ROM durante la paginación automática. La entrada por NMI
o por determinadas rutinas de ROM puede cambiar el mapa bajo. Con RAM
integral en los +2A/B y +3, esta implementación inhibe la superposición
automática de esxDOS. No uses `#E3` como prueba de presencia.

**Puerto serie de la Maple.** El [selector `#FC3B` y el acceso `#FD3B`](https://github.com/anarsoul/divtiesus_maple/blob/77932b8/cpld/config.vh)
dan acceso indirecto a `#C6` (datos) y `#C7` (estado). El
[reloj del CPLD](https://github.com/anarsoul/divtiesus_maple/blob/77932b8/cpld/tld_divtiesus.v) fija la velocidad nominal de
115200 baudios. El parámetro de 24 MHz del diseño corresponde al periférico.

- [Estado compatible con ZX-Uno](https://github.com/anarsoul/divtiesus_maple/blob/77932b8/cpld/zxunouart.v). El bit 7 indica
  RX pendiente y el 6 TX ocupado. Leer estado conserva el dato. Escribir
  mientras TX está ocupado descarta el byte. Una ISR que use el selector
  debe restaurarlo antes de volver.
- El [receptor](https://github.com/anarsoul/divtiesus_maple/blob/77932b8/cpld/uart.v) retiene un solo byte y activa RTS hasta
  que se lee `#C6`. El ESP debe respetar CTS. En TX el CPLD carece de entrada
  de control de flujo. Comprueba el [core ZX-Uno](https://github.com/mcleod-ideafix/zxuno_spectrum_core/blob/6302d3b/common/zxunouart.v) o la revisión concreta
  antes de extrapolar a otra tarjeta.

## Antes de medir

1. Anota ordenador, placa, ROM o core, UART, firmware del ESP, formato y
   control de flujo. En Next guarda `#00`, `#01`, `#03`, `#05`, `#07`, `#08`,
   `#0E`, `#0F` y `#11`. Registra el banco de código, pila y buffers.
2. En Classic usa el reloj fijo del modelo. Los **304 T** son un cálculo a
   3,5 MHz. Los **308–312 T** de la [calibración divTIESUS](divmmc-ab.md#why-the-304-t-model-overestimates-b)
   son intervalos compatibles con las observaciones. Los 70908 T/cuadro
   medidos, [publicados como 70900,9375](divmmc-ab.md#sub-frame-result-2026-12-12), no determinan
   por sí solos la frecuencia del oscilador.
   Los 2431–2496 T de [las pruebas de estrés](../tests/test_classic.py)
   inyectan esperas del periférico. Nunca conviertas esas esperas en modos
   turbo del ZX.
3. Comprueba bloques de un byte y largos, RX pendiente, TX ocupado, plazos
   y errores. Separa los T del modelo de las medidas físicas e indica qué
   binario se probó. Repite en la placa objetivo antes de atribuirle el
   resultado. [Comparación divTIESUS](divmmc-ab.md) · [Batería Next](next-batch.md) · [Fuentes y revisiones](sources.md)
