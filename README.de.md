# UartZX

[English](README.md) | [Español](README.es.md) | [Français](README.fr.md) | **Deutsch**

Gemeinsame Z80-Assembler-UART-Treiber für ESP-Wi-Fi-Module und `z88dk`-C-Bindings für ZX Spectrum (divMMC/ZX-Uno, ZX Spectrum Next, AY-3-8912) unter einer portablen API.

| Backend | Hardware & Baudrate | Minimaler Kern | Voll kompatibel | Status-RAM | Bisherige Testergebnisse |
|---|---|---:|---:|---:|---|
| **divMMC / ZX-Uno** | `#FC3B`/`#FD3B` (divTIESUS, ZX-Uno), fest `115200` | `77 B` | `167 B` | `1 B` | Realer divTIESUS bei 3,5 MHz · [Dauerduplex](docs/divmmc-ab.md#fast-duplex-on-divtiesus-2026-12-12) `9,654 kB/s` je Richtung (`+16,30%`) |
| **ZX Spectrum Next** | Interne UART `#133B`–`#163B`, `9600`–`2000000` | `192 B` | `350 B` | `3 B` | Realer Next (`Core 3.02.04`, `2 Mbaud`): `44/44`-Suite, `5 min` Duplex, `80,0 KiB/s` Ring, `zxnDMA` RX, `47,06 KiB/s` IM2 |
| **AY-3-8912** | Bit-banged Port A, fest `9600` (`48K`/`128K`) | `332 B` | `433 B` | `3 B` | Bit-/Frame-exakte Emulation (`48K`, `128K`, ±2,5 % Drift); Hardware-Test offen |

[Hardware-Referenz auf Englisch](docs/hardware.md) · [Español](docs/hardware.es.md) — ZX-Modelle mit festem CPU-Takt, Next KS1–KS3, divMMC-Platinen und UARTs.

---

## Setup auswählen

| Ziel | Einzubindende Dateien | Code + Status | Hinweise |
|---|---|---|---|
| **C-Programm (`z88dk`: `sccz80`, `sdcc_iy`, `sdcc_ix`)** | [uartzx.h](bindings/z88dk/uartzx.h) + die Bibliothek aus [uartzx_next.lst](bindings/z88dk/uartzx_next.lst), [uartzx_divmmc.lst](bindings/z88dk/uartzx_divmmc.lst) oder [uartzx_ay.lst](bindings/z88dk/uartzx_ay.lst) | Ab `+88 B` (divMMC), `+218 B` (Next), `+358 B` (AY) | Der Linker nimmt nur, was das Programm aufruft (Werte: `init` + `read` + `write`, `zsdcc`); gesamte UART-Logik bleibt in Z80-ASM; siehe [z88dk C-Bindings](bindings/z88dk/README.md) |
| **ASM, der sich selbst zuschneidet (`sjasmplus`)** | `src/<backend>_auto.inc` + `src/<backend>_vars.inc` | Kern + referenzierte Module | `IFUSED` assembliert ein optionales Modul nur, wenn das Programm dessen Einsprungpunkt referenziert; dieselben Bytes wie bei Auswahl von Hand |
| **Portabler ASM über Backends** | `src/<backend>.inc` + `src/send.inc` + `src/<backend>_vars.inc` | `191–457 B` + `1–3 B` | Identische Einsprungpunkte für divMMC, Next, AY |
| **Next Massentransfer (`2 Mbaud`, RTS/CTS)** | `next_core.inc` + `next_vars.inc` + `next_baud_khz.inc` + `next_baud_2000000.inc` + `next_flow.inc` + `next_write_block.inc` + `next_read_block_now.inc` + RX per `next_dma_block.inc` oder per `ring256_init.inc` + `ring256_read.inc` + `next_ring256_fast.inc` + `ring256_vars.inc` | `+278 B` (DMA) oder `+298 B` + `3 B` + `256 B` Ring | Über die CPU senden. Die nach DMA verbleibenden Bytes mit `uart_read_block_now` oder den Ringpuffer mit `uart_ring_read` lesen. |
| **Asynchroner Empfang auf dem Next mit IM2 (`core >= 3.02.00`)** | `next_core.inc` + `next_vars.inc` + `next_read_block_now.inc` + `ring256_init.inc` + `ring256_read.inc` + `next_ring256_fast.inc` + `next_im2_ring.inc` + `ring256_vars.inc` + `next_im2_rx.inc` | `+263 B` + `3 B` + `256 B` Ring | Bei aktiviertem RX liest nur die ISR aus dem FIFO. Nach jedem `uart_ring_read`, auch bei leerem Ring, [`game_im2_service` unter DI](examples/next_im2_rx.inc) aufrufen, um Rahmenfehler zu erkennen und RX bei Bedarf wieder zu aktivieren. |
| **Polling auf Next oder Classic** | `GAME_RING_DRAIN` + `GAME_TRY_WRITE` + `game_frame_loop.inc` | `+29 B` | Ein Aufruf pro Bild reicht nur für vereinzelte Nachrichten. Auf divMMC / ZX-Uno überträgt ein Aufruf meist ein Byte je Richtung. Bei 2 Mbaud RX auch zwischen den Bildern bedienen oder RTS/CTS aushandeln. Siehe [Polling-Beispiel](examples/game_frame_loop.inc). |
| **Classic mit knappem RAM oder Duplex** | `divmmc_fast.inc` + App-Fehlerhandler (`examples/classic_uart.inc`), plus `divmmc_try_write_fast.inc` für Duplex | `88 B` + `1 B` (`+25 B` Duplex) | [Standard](examples/divmmc_duplex.inc) (`63 B`). [Schneller Dauerduplexbetrieb](examples/divmmc_duplex_shared.inc) (`157 B`). |
| **AY ohne Musik-/Rauschstörung** | `ay_init_keep_mixer.inc` vor `ay_core.inc` | `+43 B` | Bewahrt PSG-Mixer-Bits außerhalb von Port A |

---

## Installation

Für gepflegte Projekte UartZX als gepinntes Git-Submodul auf einem geprüften Commit einbinden (siehe [Abhängigkeitsleitfaden](docs/dependency-integration.md)):

```sh
git submodule add -b main https://github.com/IgnacioMonge/UartZX.git vendor/UartZX
git -C vendor/UartZX checkout --detach 65458067e89fdd74addf876f544219846ee870be
git add .gitmodules vendor/UartZX
```

Bei direkter Kopie von `src/` die Verzeichnisstruktur unverändert lassen. Für `z88dk-z80asm` muss `-IUartZX/src` übergeben werden, damit verschachtelte Includes gefunden werden; `sjasmplus` löst relativ zur einbindenden Datei auf.

---

## Schnellstart

### Assembler (`sjasmplus`)

Dieses `sjasmplus`-Beispiel sendet `AT` auf einer ruhigen Verbindung und liefert `CF=1` nach einer vollständigen Zeile `OK\r\n` (Echos und führende Leerzeilen werden ignoriert). Das Poll-Budget in `DE` passend zu CPU-Takt und ESP-Frist wählen:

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

### Assembler (`z88dk-z80asm`)

Statusdateien sind nullinitialisiert und gehören in `bss_user` (RAM):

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

`bindings/z88dk/uartzx.h` einbinden, die Bibliothek des Backends einmal aus seiner Modulliste (`uartzx_next.lst`, `uartzx_divmmc.lst` oder `uartzx_ay.lst`) bauen und linken: Ins Binary gelangen nur die Routinen, die das Programm aufruft.

```sh
# Einmal pro Backend (next, divmmc oder ay); -O hält die Objekte aus UartZX heraus
z88dk-z80asm -IUartZX/src -IUartZX/bindings/z88dk -Obuild/uartzx \
    -xbuild/uartzx_next.lib @UartZX/bindings/z88dk/uartzx_next.lst

# ZX Spectrum Next (zsdcc, ohne IY) oder sccz80 (-clib=new)
zcc +zxn -vn -clib=sdcc_iy -IUartZX/bindings/z88dk main.c -Lbuild -luartzx_next -o app -create-app

# Classic Spectrum: divMMC / ZX-Uno (-luartzx_divmmc) oder AY (-luartzx_ay)
zcc +zx -vn -clib=sdcc_iy -IUartZX/bindings/z88dk main.c -Lbuild -luartzx_divmmc -o app -create-app
```

Siehe [bindings/z88dk/README.md](bindings/z88dk/README.md) für die C-API, den 256-Byte-Ringpuffer, gemessene Größen und den Ein-Objekt-Build früherer Versionen (`uartzx_<backend>.asm`).

### Minimale kompatible Auswahl

Für **divMMC / ZX-Uno**:

```asm
    include "UartZX/src/divmmc_core.inc"
    include "UartZX/src/divmmc_vars.inc"
```

Auf dem **ZX Spectrum Next** speichert `uart_init` den Videomodus. [`uart_set_baud`](docs/integration.md#next-tx-completion-and-effective-fast-rates) verwendet ihn erneut, ohne Interrupts zu sperren. Beide Kerne enthalten die `115200`-Tabelle und `uart_set_divisor` für einen bereits ausgewählten Tabelleneintrag.

```asm
    include "UartZX/src/next_core.inc"
    include "UartZX/src/next_vars.inc"
```

Für **AY-3-8912**:

```asm
    include "UartZX/src/ay_core.inc"
    include "UartZX/src/ay_vars.inc"
```

- **Minimaler Classic-Fast-TX (Eingabe in L):** `divmmc_fast.inc` nutzen (`uart_write_fast`: bewahrt `E`/`HL`, `0 B` interner TX-Stack, `143 T` pro bereitem Byte; siehe [examples/classic_uart.inc](examples/classic_uart.inc), gesamt `88 B`). Für verschachteltes RX/TX `divmmc_try_write_fast.inc` ergänzen ([Flag-Vertrag](docs/integration.md#interleaving-divmmc--zx-uno-rx-and-tx)).
- **Den Assembler wählen lassen (`sjasmplus`):** `include "UartZX/src/<backend>_auto.inc"` anstelle der obigen Auswahl assembliert den Kern und nur die optionalen Module, deren Einsprungpunkte das Programm referenziert (`IFUSED`); dieselben `_vars.inc` ergänzen.
- **Nicht mischen:** ein vollständiges Backend (`<backend>.inc`) darf nicht mit bereits enthaltenen Einzelmodulen kombiniert werden.

---

## API und Kosten

Alle Backends bieten dieselben portablen Kernroutinen (exakte Registerverträge und T-States stehen im Header jeder `_core.inc`-Datei sowie in [docs/design.md](docs/design.md)):

| Routine | Eingang | Ausgang |
|---|---|---|
| `uart_init` | — | Treiber bereit, Fehler-Latches gelöscht |
| `uart_read` | — | `CF=1, A=Byte`, oder `CF=0`: leer oder durch RX-Fehler blockiert |
| `uart_read_raw` | — | Liest trotz vorheriger RX-Fehler, speichert aber neue Fehler |
| `uart_ready` | — | `CF=1`, wenn `uart_read` ein Byte liefern würde (nicht-destruktiv). Auf AY nur ein bereits gehaltenes zweites Byte: mit `uart_read` pollen |
| `uart_write` | `A=Byte` | `CF=0` gesendet, `CF=1` fehlgeschlagen; bewahrt `A, BC, DE, HL` |
| `uart_flush` | — | Verwirft ausstehende Eingaben und löscht RX-Fehler bei Erfolg (`CF=1` bei Timeout) |
| `uart_read_block` | `HL=Puffer, B=Platz` | `HL=nächste Pos., D=Restplatz, CF=1` wenn voll |
| `uart_write_string` (`send.inc`) | `HL=NUL-Text` | `CF=1, HL` auf ungesendetem Byte bei Fehler |
| `uart_write_block` (`send.inc`) | `HL=Daten, BC=Länge` | `CF=1, HL, BC` auf ungesendetem Byte bei Fehler |

### Optionale Kosten

Jedes optionale Modul kostet die aufgeführten Code-Bytes und **0 B** zusätzliches RAM, sofern nicht anders vermerkt (`ring256_vars.inc` benötigt `3 B` plus einen seitengerecht ausgerichteten `256 B`-Puffer der Anwendung). Konstanten belegen keinen Speicher.

| Include / Einsprung | divMMC | Next | AY | Zweck |
|---|---:|---:|---:|---|
| `divmmc_write.inc` / `uart_write` | `12 B` | — | — | Wrapper mit `A`-Eingang über `uart_write_fast` |
| `divmmc_tx_fail.inc` / `uart_tx_fail` | `7 B` | — | — | Standard-Latch `uart_tx_failed = 1` |
| `divmmc_try_write_fast.inc` / `uart_try_write_fast` | `25 B` | — | — | Nicht-blockierender TX-Versuch + RX-Hinweis |
| `<backend>_ready.inc` / `uart_ready` | `12 B` | `19 B` | `11 B` | Nicht-destruktive RX-Prüfung |
| `<backend>_flush.inc` / `uart_flush` | `12 B` | `51 B` | `36 B` | Vollständiges Leeren + RX-Fehlerbereinigung |
| `<backend>_read_block.inc` / `uart_read_block` | `66 B` | `57 B` | `11 B` | Begrenztes Block-Lesen |
| `send.inc` (`send_string` `10 B` + `send_block` `14 B`) | `24 B` | `24 B` | `24 B` | Portabler String- und Block-Versand |
| `ring256.inc` + `ring256_vars.inc` | `113 B + 3 B` | `113 B + 3 B` | `113 B + 3 B` | Nicht-blockierender 255-Byte-Ring; jede Routine ist auch ein Einzelmodul: `ring256_init.inc` `11 B`, `_used` `9 B`, `_free` `10 B`, `_push` `20 B`, `_pop` `17 B`, `_drain` `46 B` |
| `ring256_read.inc` / `uart_ring_read` | `42 B` | `42 B` | `42 B` | Kopiert bis zu `B` wartende Bytes in einem Aufruf aus dem Ring (`21 T/Byte`) |
| `next_ring256_fast.inc` / `uart_ring_drain_fast` | — | `55 B` | — | Schneller Blocktransfer FIFO -> Ring |
| `next_dma_block.inc` / `uart_dma_read_block` | — | `88 B` | — | `zxnDMA`-RX-Bursts (`384 B` bei `RX_NEAR_FULL`; nur RX) |
| `next_im2_ring.inc` / `uart_im2_*` | — | `71 B` | — | Hardware-IM2-UART0-RX-ISR mit Early-RETI (`Core >= 3.02.00`) |
| `next_read_block_now.inc` / `uart_read_block_now` | — | `30 B` | — | Leert bis zu `B` Bytes, kehrt bei leerem FIFO zurück |
| `next_read_near_full.inc` / `uart_read_near_full` | — | `34 B` | — | Reiner CPU-Burst (`<= 256 B` bei `RX_NEAR_FULL`, `34 T/Byte` Modell, ohne `DI`/`0x6B`) |
| `next_write_block.inc` / `uart_write_block_fast` | — | `80 B` | — | Schneller CPU-Block-TX ([`117 T`](docs/design.md#block-and-ring-costs) pro Bytepaar bei freier FIFO, ohne Next-Waitstates) |
| `next_try_write.inc` / `uart_try_write` | — | `32 B` | — | Nicht-blockierender Einzel-TX-Versuch |
| `next_flush_budget.inc` / `uart_flush_budget` | — | `51 B` | — | Durch Abtastbudget begrenztes Flush |
| `next_tx_idle.inc` / `uart_tx_idle` | — | `18 B` | — | Prüft Abschluss des TX-Schieberegisters |
| `next_reset.inc` / `uart_esp_reset_*` | — | `23 B` | — | IFF-bewahrendes ESP-Reset-Assert/Release |
| `next_esp_reset.inc` | — | `31 B` | — | Klassischer ESP-Reset mit Frame-Warteschleife |
| `next_flow.inc` / `uart_flow_enable`, `_disable` | — | `32 B` | — | Hardware-RTS/CTS-Steuerung (nach Board-/Core-Prüfung) |
| `next_baud_khz.inc` | — | `32 B` | — | Effektive `AT+UART_CUR`-Raten per `NextReg 0x11 & 7` |
| `next_baud_*.inc` (`9600`/`19200`/`38400`/`57600`/`230400`/`460800`/`576000`/`921600`/`1152000`/`2000000`) | — | je `16 B` | — | Optionale Teiler-Tabellen (`115200` steckt in `next_core.inc`) |
| `ay_init_keep_mixer.inc` / `uart_init_keep_mixer` | — | — | `43 B` | Erhält bestehende AY-Ton-/Rausch-Bits |
| `ay_speed.inc` / `uart_esp_set_9600` | — | — | `87 B` | Speichert `9600,8,1,0,2` dauerhaft im ESP-Flash (`6,4 ms` ohne Interrupts) |

| Gesamtkonfiguration (Code + Status) | divMMC | Next | AY |
|---|---:|---:|---:|
| Minimaler kompatibler Kern | `77 + 1 B` | `192 + 3 B` | `332 + 3 B` |
| divMMC-Kern ohne blockierendes Schreiben (`divmmc_core_try.inc` + `divmmc_try_write_fast.inc`) | `59 + 1 B` | — | — |
| Next-Kern ohne blockierendes Schreiben (`next_core_try.inc` + `next_try_write.inc`) | — | `175 + 3 B` | — |
| Voll kompatibel (`<backend>.inc`) | `167 + 1 B` | `350 + 3 B` | `433 + 3 B` |
| Voll + `send.inc` + alle optionalen Module/Tabellen, ohne Ring, DMA und IM2 | `216 + 1 B` | `843 + 3 B` | `544 + 3 B` |
| Dasselbe mit Ring-Modulen, DMA und IM2 (plus `256 B`-Puffer) | `371 + 4 B` | `1212 + 6 B` | `699 + 6 B` |

### Verträge und Hardware-Grenzen

- **Quelltext-Portabilität:** `src/` nutzt ausschließlich gemeinsame Syntax von `sjasmplus` und `z88dk-z80asm` (keine lokalen Labels, Makros, Sections oder `#`-Literale); nur die `*_auto.inc`-Selektoren sind `sjasmplus`-spezifisch (`IFUSED`). Keine Routine nutzt `IX` oder `IY`; nur AY nutzt `EXX`/`AF'`.
- **divMMC / ZX-Uno:** 1-Byte-RX-Puffer; CTS am ESP **muss** aktiv sein (`AT+UART_CUR=115200,8,1,0,2`). ISRs mit `#FC3B`-Zugriff müssen den vorherigen Index wiederherstellen.
- **ZX Spectrum Next:** Rahmen- oder Overflow-Fehler sperren `uart_read`, bis `uart_flush`/`uart_flush_budget` `2048` ruhige leere Samples sehen. `uart_write_block` liest beim Senden kein RX — folge [docs/integration.md#simultaneous-next-rx-and-tx](docs/integration.md#simultaneous-next-rx-and-tx) oder handle RTS/CTS aus ([examples/next_flow_uart.inc](examples/next_flow_uart.inc)).
- **Next-Hardwaregrenzen (`Core 3.02.04` verifiziert):**
  - **Kein `zxnDMA`-TX:** DMA-Schreibzugriffe auf Port `0x133B` senden alte TX-FIFO-BRAM-Bytes erneut; immer `uart_write_block_fast` (oder `uart_write`) verwenden.
  - **Hardware-IM2 Early-RETI:** `next_im2_ring.inc` führt unter `DI` vor dem Leeren ein `RETI` (`uart_im2_early_reti`) aus, sodass `im2_int_req` ohne 2-Mbaud-Blindfenster zurückgesetzt wird. Da Early-RETI `o_dma_int` für jede über `NextReg 0xCE` unterbrechbare `zxnDMA`-Kopie (auch Speicher-zu-Speicher) freigibt, DMA-Bursts ohne Flow-Control auf den RX-FIFO-Spielraum begrenzen und niemals UART0-IM2 gleichzeitig mit UART0-DMA kombinieren. Beim Aktivieren/Rearmen von `NextReg 0xC6` unter `DI` erst `0xC6` aktivieren, dann Rest-FIFO leeren und sowohl `CF=1` (Ring voll) als auch `uart_rx_errors != 0` prüfen.
- **AY-3-8912:** läuft mit gesperrten Interrupts und kehrt mit `EI` zurück. Code und Stack müssen in nicht-kontendiertem RAM liegen.

---

## Fehlerbehebung

- **Lesen bleibt nach einem Burst am Next dauerhaft stehen:** ein RX-Overflow- oder Framing-Fehler ist in `uart_rx_errors` gespeichert. `uart_flush` oder `uart_flush_budget` (bzw. `uart_init`) aufrufen; `uart_read` blockiert fehlerhafte Streams absichtlich bis zur Bereinigung.
- **DMA-TX sendet Müll oder wiederholt alte Pakete am Next:** reale Silizium-Einschränkung von `Core 3.02.04` auf `zxnDMA -> 0x133B`. Stattdessen `uart_write_block_fast` oder `uart_write` nutzen.
- **Hardware-IM2 feuert nur einmal oder hängt beim Rearm:** `NextReg 0xC6` **vor** dem Leeren des Rest-FIFOs aktivieren, `uart_im2_early_reti` beibehalten und beim Rearm sowohl `uart_rx_errors != 0` (RX maskieren + `uart_flush`) als auch `CF=1` prüfen.
- **TX wirkt bereit oder 48K Classic (`divMMC`) liest Müllbytes:** ein unbeschalteter `#FC3B`/`#FD3B`-Bus liefert schwebende Bildschirm-/Attributbytes. Startwartezeiten begrenzen und eine vollständige Zeile `OK\r\n` verlangen.
- **Fehlerhafte 9600-Baud-Frames am AY:** sicherstellen, dass Interrupts das Lesen nicht verzögern, Code/Stack in nicht-kontendiertem RAM liegen und der ESP bereits auf `9600,8,1,0,2` steht (`uart_esp_set_9600` schreibt dauerhaft in den ESP-Flash).

---

## Tests und Hardware-Verifikation

Gesamte Test-Suite ausführen (`sjasmplus`, `z88dk-z80asm` und `z80==1.2.0` nötig; `zcc` für C-Bindings):

```sh
python -m unittest discover tests
```

Hardware-Berichte und Messsonden:
- [divMMC Hardware-A/B-Vergleich](docs/divmmc-ab.md) (`48` vs. `95` Frames bei `3,5 MHz`). [Statusabfrage am 3. Dezember](docs/divmmc-ab.md#status-polling-comparison-2026-12-03) (`48`/`48`). [Kompakte und schnelle Schleife](docs/divmmc-ab.md#fast-duplex-on-divtiesus-2026-12-12) (`8,301` → `9,654 kB/s` je Richtung).
- [Next-Telemetrie-Sonde](docs/next-probe.md) und [One-Launch Next-Suite](docs/next-batch.md) (`44/44` Fälle + `5 min` Duplex-Dauertest bei `115200` und `2 Mbaud`).
- [CHANGELOG.md](CHANGELOG.md) für Messwerte je Revision, inkl. Phase 2/3 am realen Next `3.02.04` (`80,0 KiB/s` `ring256`, `zxnDMA`-RX, Early-RETI IM2 `3/3`).

---

## Repository-Struktur und Herkunft

| Pfad | Aufgabe |
|---|---|
| `src/` | Z80-Treiberkerne, optionale Module, selbstzuschneidende `*_auto.inc`-Includes, Baud-Tabellen und `*_vars.inc`-Statusdateien |
| [bindings/z88dk/](bindings/z88dk/README.md) | `uartzx.h`, Modullisten `uartzx_<backend>.lst` für Bibliotheken, die nur Aufgerufenes linken, und Ein-Objekt-Wrapper `uartzx_<backend>.asm` (`sccz80`, `zsdcc`) |
| `examples/` | [classic_uart.inc](examples/classic_uart.inc), [divmmc_duplex.inc](examples/divmmc_duplex.inc), [divmmc_duplex_shared.inc](examples/divmmc_duplex_shared.inc), [next_flow_uart.inc](examples/next_flow_uart.inc), [next_im2_rx.inc](examples/next_im2_rx.inc), [game_frame_loop.inc](examples/game_frame_loop.inc), [receive_once.inc](examples/receive_once.inc), Sonden-Quellen |
| `docs/` | [design.md](docs/design.md), [integration.md](docs/integration.md), [dependency-integration.md](docs/dependency-integration.md), [baseline-review.md](docs/baseline-review.md), [sources.md](docs/sources.md), [external-comparisons.md](docs/external-comparisons.md), Hardware-Berichte |
| `tools/` | `compare_ports.py` (Port-/T-State-Regressionsprüfung), `next_probe.py` (NEX-Telemetrie) |
| `tests/` | Assembler-Parität, HDL-basierte UART-Modelle, Interrupt-Timing, C-Bindings, Modularität und README-Tests |
| [CHANGELOG.md](CHANGELOG.md) | Versions- und Hardware-Historie |

UartZX vereint die UART-Treiber aus [NetManZX](https://github.com/IgnacioMonge/NetManZX) (abgeleitet von Alex Nihirashs [netman-zx](https://github.com/nihirash/netman-zx)), [BridgeZX](https://github.com/IgnacioMonge/BridgeZX), [SpecTalkZX](https://github.com/IgnacioMonge/spectalkzx), [BitStream](https://github.com/IgnacioMonge/BitStream) und NetChessZX, abgeglichen gegen die veröffentlichten HDLs von [ZX-Uno](https://github.com/mcleod-ideafix/zxuno_spectrum_core), [divTIESUS](https://github.com/anarsoul/divtiesus_maple) und [ZX Spectrum Next](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA).

---

## Lizenz

[MIT](LICENSE): frei nutzbar, veränderbar und in freien oder kommerziellen Projekten mit Copyright-Hinweis weitergebbar.

Eine vorab zu prüfende Ausnahme: Der zeitkritische Empfangscode in `src/ay_core.inc` stammt über NetManZX aus [netman-zx](https://github.com/nihirash/netman-zx) von Alex Nihirash. Die Schleifen für Startbit-Warten, Bestätigung und zweites Byte sind nahezu unverändert; die am 2026-11-22 kürzer neu geschriebenen Sende-/Abtastschleifen bilden das Original-Timing T-State-genau nach und bleiben daher davon abgeleitet. `netman-zx` veröffentlicht keine Lizenzdatei (geprüft am 2026-11-16 bei Commit `9cd6173`), und in diesem Repository ist keine Lizenz oder Erlaubnis des Autors für diesen Code hinterlegt.
