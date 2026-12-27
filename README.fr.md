# UartZX

[English](README.md) | [Español](README.es.md) | **Français** | [Deutsch](README.de.md)

Pilotes UART Wi-Fi ESP partagés en assembleur Z80 et bindings C pour `z88dk` sur ZX Spectrum (divMMC/ZX-Uno, ZX Spectrum Next, AY-3-8912) derrière une API portable unique.

| Backend | Matériel et débit | Noyau minimal | Complet compatible | RAM d'état | Résultats des essais précédents |
|---|---|---:|---:|---:|---|
| **divMMC / ZX-Uno** | `#FC3B`/`#FD3B` (divTIESUS, ZX-Uno), fixe `115200` | `77 B` | `167 B` | `1 B` | divTIESUS réel à 3,5 MHz · [duplex continu](docs/divmmc-ab.md#fast-duplex-on-divtiesus-2026-12-12) `9,654 kB/s` par sens (`+16,30%`) |
| **ZX Spectrum Next** | UART interne `#133B`–`#163B`, `9600`–`2000000` | `192 B` | `350 B` | `3 B` | Next réel (`core 3.02.04`, `2 Mbaud`) : batterie `44/44`, duplex `5 min`, anneau `80,0 KiB/s`, `zxnDMA` RX, IM2 `47,06 KiB/s` |
| **AY-3-8912** | Bit-banged port A, fixe `9600` (`48K`/`128K`) | `332 B` | `433 B` | `3 B` | Émulation exacte bit/frame (`48K`, `128K`, dérive ±2,5 %) ; test matériel en attente |

[Matériel en anglais](docs/hardware.md) · [Español](docs/hardware.es.md) — modèles ZX et fréquences fixes, Next KS1–KS3, cartes divMMC et UART.

---

## Choisir sa configuration

| Objectif | Fichiers à inclure / lier | Code + état | Notes |
|---|---|---|---|
| **Programme C (`z88dk` : `sccz80`, `sdcc_iy`, `sdcc_ix`)** | [uartzx.h](bindings/z88dk/uartzx.h) + la bibliothèque construite depuis [uartzx_next.lst](bindings/z88dk/uartzx_next.lst), [uartzx_divmmc.lst](bindings/z88dk/uartzx_divmmc.lst) ou [uartzx_ay.lst](bindings/z88dk/uartzx_ay.lst) | Dès `+88 B` (divMMC), `+218 B` (Next), `+358 B` (AY) | L'éditeur de liens ne prend que ce que le programme appelle (chiffres : `init` + `read` + `write`, `zsdcc`) ; toute la logique UART reste en ASM Z80 ; voir [bindings C z88dk](bindings/z88dk/README.md) |
| **ASM qui se dimensionne seul (`sjasmplus`)** | `src/<backend>_auto.inc` + `src/<backend>_vars.inc` | Noyau + feuilles référencées | `IFUSED` n'assemble une feuille optionnelle que si le programme référence son point d'entrée ; mêmes octets qu'en choisissant les feuilles à la main |
| **ASM portable entre backends** | `src/<backend>.inc` + `src/send.inc` + `src/<backend>_vars.inc` | `191–457 B` + `1–3 B` | Points d'entrée identiques sur divMMC, Next et AY |
| **Transferts massifs Next (`2 Mbaud`, RTS/CTS)** | `next_core.inc` + `next_vars.inc` + `next_baud_khz.inc` + `next_baud_2000000.inc` + `next_flow.inc` + `next_write_block.inc` + `next_read_block_now.inc` + RX par `next_dma_block.inc`, ou par `ring256_init.inc` + `ring256_read.inc` + `next_ring256_fast.inc` + `ring256_vars.inc` | `+278 B` (DMA) ou `+298 B` + `3 B` + anneau `256 B` | Utiliser le processeur pour TX. Lire le reste après DMA avec `uart_read_block_now` ou les blocs de l’anneau avec `uart_ring_read`. |
| **Réception asynchrone sur Next avec IM2 (`core >= 3.02.00`)** | `next_core.inc` + `next_vars.inc` + `next_read_block_now.inc` + `ring256_init.inc` + `ring256_read.inc` + `next_ring256_fast.inc` + `next_im2_ring.inc` + `ring256_vars.inc` + `next_im2_rx.inc` | `+263 B` + `3 B` + anneau `256 B` | Quand RX est armée, seule l’ISR lit la FIFO. Après chaque `uart_ring_read`, même si le résultat est nul, appeler [`game_im2_service` sous DI](examples/next_im2_rx.inc) pour détecter les erreurs de trame et réarmer si nécessaire. |
| **Scrutation sur Next ou Classic** | `GAME_RING_DRAIN` + `GAME_TRY_WRITE` + `game_frame_loop.inc` | `+29 B` | Une fois par trame pour des messages espacés uniquement. Sur divMMC / ZX-Uno, un appel transfère en général un octet par sens. À 2 Mbaud, traiter RX entre les trames ou négocier RTS/CTS. Voir [l’exemple](examples/game_frame_loop.inc). |
| **Classic à RAM réduite ou duplex entrelacé** | `divmmc_fast.inc` + gestion d'échec app (`examples/classic_uart.inc`), ajouter `divmmc_try_write_fast.inc` en duplex | `88 B` + `1 B` (`+25 B` duplex) | [Standard](examples/divmmc_duplex.inc) (`63 B`). [Duplex continu rapide](examples/divmmc_duplex_shared.inc) (`157 B`). |
| **AY en conservant la musique / le bruit** | `ay_init_keep_mixer.inc` avant `ay_core.inc` | `+43 B` | Préserve les bits du mixeur PSG hors port A |

---

## Installation

Pour un projet suivi, épinglez UartZX comme sous-module Git sur un commit vérifié (voir le [guide de dépendance](docs/dependency-integration.md)) :

```sh
git submodule add -b main https://github.com/IgnacioMonge/UartZX.git vendor/UartZX
git -C vendor/UartZX checkout --detach 934da08dca98442db2d79745d56c9e54549d6898
git add .gitmodules vendor/UartZX
```

Pour copier `src/` directement, conservez la structure du dossier intacte. Avec `z88dk-z80asm`, ajoutez `-IUartZX/src` afin de résoudre les inclusions imbriquées ; `sjasmplus` les résout relativement au fichier appelant.

---

## Démarrage rapide

### Assembleur (`sjasmplus`)

Cet exemple `sjasmplus` envoie `AT` sur une ligne inactive et renvoie `CF=1` après une ligne complète `OK\r\n` (en ignorant échos et lignes vides initiales). Dimensionnez le budget d'attente dans `DE` selon la fréquence CPU et le délai de l'ESP :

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

### Assembleur (`z88dk-z80asm`)

Les fichiers d'état sont initialisés à zéro et peuvent donc résider dans `bss_user` (RAM) :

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

Incluez `bindings/z88dk/uartzx.h`, construisez une fois la bibliothèque du backend depuis sa liste de modules (`uartzx_next.lst`, `uartzx_divmmc.lst` ou `uartzx_ay.lst`) et liez-la : seules les routines appelées par le programme arrivent dans le binaire.

```sh
# Une fois par backend (next, divmmc ou ay) ; -O garde les objets hors de UartZX
z88dk-z80asm -IUartZX/src -IUartZX/bindings/z88dk -Obuild/uartzx \
    -xbuild/uartzx_next.lib @UartZX/bindings/z88dk/uartzx_next.lst

# ZX Spectrum Next (zsdcc, sans IY) ou sccz80 (-clib=new)
zcc +zxn -vn -clib=sdcc_iy -IUartZX/bindings/z88dk main.c -Lbuild -luartzx_next -o app -create-app

# Spectrum classique : divMMC / ZX-Uno (-luartzx_divmmc) ou AY (-luartzx_ay)
zcc +zx -vn -clib=sdcc_iy -IUartZX/bindings/z88dk main.c -Lbuild -luartzx_divmmc -o app -create-app
```

Voir [bindings/z88dk/README.md](bindings/z88dk/README.md) pour l'API C, l'anneau aligné sur 256 octets, les tailles mesurées et la compilation en un seul objet des versions précédentes (`uartzx_<backend>.asm`).

### Sélections minimales compatibles

Pour **divMMC / ZX-Uno** :

```asm
    include "UartZX/src/divmmc_core.inc"
    include "UartZX/src/divmmc_vars.inc"
```

Sur **ZX Spectrum Next**, `uart_init` mémorise le mode vidéo. [`uart_set_baud`](docs/integration.md#next-tx-completion-and-effective-fast-rates) le réutilise sans masquer les interruptions. Les deux noyaux incluent la table de `115200` et `uart_set_divisor` pour une entrée déjà sélectionnée.

```asm
    include "UartZX/src/next_core.inc"
    include "UartZX/src/next_vars.inc"
```

Pour **AY-3-8912** :

```asm
    include "UartZX/src/ay_core.inc"
    include "UartZX/src/ay_vars.inc"
```

- **TX rapide minimal Classic (entrée en L) :** utilisez `divmmc_fast.inc` (`uart_write_fast` : préserve `E`/`HL`, `0 B` de pile TX interne, `143 T` par octet prêt ; voir [examples/classic_uart.inc](examples/classic_uart.inc), `88 B` au total). Ajoutez `divmmc_try_write_fast.inc` pour le RX/TX entrelacé ([contrat des flags](docs/integration.md#interleaving-divmmc--zx-uno-rx-and-tx)).
- **Laissez l'assembleur choisir (`sjasmplus`) :** `include "UartZX/src/<backend>_auto.inc"` à la place des sélections ci-dessus assemble le noyau et seulement les feuilles optionnelles dont le programme référence un point d'entrée (`IFUSED`) ; ajoutez les mêmes `_vars.inc`.
- **Ne mélangez pas** un backend complet (`<backend>.inc`) avec des feuilles optionnelles déjà incluses.

---

## API et coûts

Chaque backend expose les mêmes points d'entrée portables (le contrat exact des registres et les T-states sont dans l'en-tête de chaque `_core.inc` et dans [docs/design.md](docs/design.md)) :

| Routine | Entrée | Sortie |
|---|---|---|
| `uart_init` | — | Pilote prêt, latches d'erreur effacés |
| `uart_read` | — | `CF=1, A=octet`, ou `CF=0` : vide ou bloqué par erreur RX |
| `uart_read_raw` | — | Lit en ignorant les erreurs RX antérieures tout en capturant les nouvelles |
| `uart_ready` | — | `CF=1` si `uart_read` a un octet prêt (non destructif). Sur AY, seul un second octet déjà retenu est vu : interroger avec `uart_read` |
| `uart_write` | `A=octet` | `CF=0` envoyé, `CF=1` échoué ; préserve `A, BC, DE, HL` |
| `uart_flush` | — | Vide la réception en attente et efface les erreurs RX si réussi (`CF=1` sur timeout) |
| `uart_read_block` | `HL=buf, B=place` | `HL=suivant, D=place restante, CF=1` si plein |
| `uart_write_string` (`send.inc`) | `HL=chaîne NUL` | `CF=1, HL` sur l'octet non envoyé en cas d'échec |
| `uart_write_block` (`send.inc`) | `HL=données, BC=long.` | `CF=1, HL, BC` sur l'octet non envoyé en cas d'échec |

### Coûts optionnels

Chaque feuille optionnelle ajoute les octets ci-dessous et **0 B** de RAM supplémentaire sauf mention (`ring256_vars.inc` ajoute `3 B` plus un tampon de `256 B` aligné sur page côté application). Les constantes n'émettent aucun octet.

| Include / point d'entrée | divMMC | Next | AY | Rôle |
|---|---:|---:|---:|---|
| `divmmc_write.inc` / `uart_write` | `12 B` | — | — | Wrapper à entrée dans `A` sur `uart_write_fast` |
| `divmmc_tx_fail.inc` / `uart_tx_fail` | `7 B` | — | — | Latch par défaut `uart_tx_failed = 1` |
| `divmmc_try_write_fast.inc` / `uart_try_write_fast` | `25 B` | — | — | Tentative TX non bloquante + indication RX en attente |
| `<backend>_ready.inc` / `uart_ready` | `12 B` | `19 B` | `11 B` | Test de disponibilité RX non destructif |
| `<backend>_flush.inc` / `uart_flush` | `12 B` | `51 B` | `36 B` | Purge complète + reprise sur erreur RX |
| `<backend>_read_block.inc` / `uart_read_block` | `66 B` | `57 B` | `11 B` | Lecture de bloc bornée |
| `send.inc` (`send_string` `10 B` + `send_block` `14 B`) | `24 B` | `24 B` | `24 B` | Envoi portable de chaînes et blocs |
| `ring256.inc` + `ring256_vars.inc` | `113 B + 3 B` | `113 B + 3 B` | `113 B + 3 B` | Anneau non bloquant de 255 octets ; chaque routine est aussi une feuille : `ring256_init.inc` `11 B`, `_used` `9 B`, `_free` `10 B`, `_push` `20 B`, `_pop` `17 B`, `_drain` `46 B` |
| `ring256_read.inc` / `uart_ring_read` | `42 B` | `42 B` | `42 B` | Copie jusqu'à `B` octets en file hors de l'anneau en un appel (`21 T/octet`) |
| `next_ring256_fast.inc` / `uart_ring_drain_fast` | — | `55 B` | — | Vidage rapide par segments contigus FIFO -> anneau |
| `next_dma_block.inc` / `uart_dma_read_block` | — | `88 B` | — | Rafales RX `zxnDMA` (`384 B` si `RX_NEAR_FULL` ; RX uniquement) |
| `next_im2_ring.inc` / `uart_im2_*` | — | `71 B` | — | ISR Hardware IM2 UART0 RX avec Early-RETI (`core >= 3.02.00`) |
| `next_read_block_now.inc` / `uart_read_block_now` | — | `30 B` | — | Draine jusqu'à `B` octets, rend la main dès FIFO vide |
| `next_read_near_full.inc` / `uart_read_near_full` | — | `34 B` | — | Rafale CPU seule (`<= 256 B` si `RX_NEAR_FULL`, `34 T/octet` modèle, sans `DI`/`0x6B`) |
| `next_write_block.inc` / `uart_write_block_fast` | — | `80 B` | — | Envoi bloc CPU rapide ([`117 T`](docs/design.md#block-and-ring-costs) par paire si la FIFO a de la place, hors wait states Next) |
| `next_try_write.inc` / `uart_try_write` | — | `32 B` | — | Sonde TX unique non bloquante |
| `next_flush_budget.inc` / `uart_flush_budget` | — | `51 B` | — | Purge de récupération bornée par échantillons |
| `next_tx_idle.inc` / `uart_tx_idle` | — | `18 B` | — | Teste la fin d'émission du registre à décalage |
| `next_reset.inc` / `uart_esp_reset_*` | — | `23 B` | — | Commande de reset ESP préservant IFF |
| `next_esp_reset.inc` | — | `31 B` | — | Reset ESP historique avec attente de frames |
| `next_flow.inc` / `uart_flow_enable`, `_disable` | — | `32 B` | — | Contrôle RTS/CTS matériel (après test carte/core) |
| `next_baud_khz.inc` | — | `32 B` | — | Débits effectifs `AT+UART_CUR` indexés par `NextReg 0x11 & 7` |
| `next_baud_*.inc` (`9600`/`19200`/`38400`/`57600`/`230400`/`460800`/`576000`/`921600`/`1152000`/`2000000`) | — | `16 B` ch. | — | Tables de diviseurs optionnelles (`115200` est dans `next_core.inc`) |
| `ay_init_keep_mixer.inc` / `uart_init_keep_mixer` | — | — | `43 B` | Préserve les réglages son/bruit du AY |
| `ay_speed.inc` / `uart_esp_set_9600` | — | — | `87 B` | Écrit durablement en flash ESP `9600,8,1,0,2` (`6,4 ms` sans interruptions) |

| Configuration totale (code + état) | divMMC | Next | AY |
|---|---:|---:|---:|
| Noyau minimal compatible | `77 + 1 B` | `192 + 3 B` | `332 + 3 B` |
| Noyau divMMC sans écriture bloquante (`divmmc_core_try.inc` + `divmmc_try_write_fast.inc`) | `59 + 1 B` | — | — |
| Noyau Next sans écriture bloquante (`next_core_try.inc` + `next_try_write.inc`) | — | `175 + 3 B` | — |
| Complet compatible (`<backend>.inc`) | `167 + 1 B` | `350 + 3 B` | `433 + 3 B` |
| Complet + `send.inc` + toutes options/tables/vitesse, sans anneau, DMA ni IM2 | `216 + 1 B` | `843 + 3 B` | `544 + 3 B` |
| Idem avec les feuilles de l'anneau, DMA et IM2 (plus le tampon de `256 B`) | `371 + 4 B` | `1212 + 6 B` | `699 + 6 B` |

### Contrats et limites par backend

- **Portabilité du source :** `src/` n'emploie que la syntaxe commune à `sjasmplus` et `z88dk-z80asm` (pas de labels locaux, macros, sections ou `#`) ; seuls les sélecteurs `*_auto.inc` sont propres à `sjasmplus` (`IFUSED`). Aucune routine n'utilise `IX` ni `IY` ; seul l'AY utilise `EXX`/`AF'`.
- **divMMC / ZX-Uno :** tampon RX d'un octet ; l'ESP **doit** activer CTS (`AT+UART_CUR=115200,8,1,0,2`). Toute ISR touchant `#FC3B` doit restaurer l'index précédent.
- **ZX Spectrum Next :** les erreurs de trame ou de débordement bloquent `uart_read` jusqu'à ce que `uart_flush`/`uart_flush_budget` obtiennent `2048` lectures calmes et vides. `uart_write_block` ne lit pas RX pendant l'envoi : suivez [docs/integration.md#simultaneous-next-rx-and-tx](docs/integration.md#simultaneous-next-rx-and-tx) ou négociez RTS/CTS ([examples/next_flow_uart.inc](examples/next_flow_uart.inc)).
- **Contraintes matérielles Next (`core 3.02.04` vérifié) :**
  - **Pas de `zxnDMA` TX :** les écritures DMA vers le port `0x133B` réémettent d'anciens octets de la BRAM TX ; utilisez toujours `uart_write_block_fast` (ou `uart_write`).
  - **Hardware IM2 Early-RETI :** `next_im2_ring.inc` appelle `RETI` (`uart_im2_early_reti`) sous `DI` avant de drainer afin d'effacer `im2_int_req` sans fenêtre aveugle à `2 Mbaud`. Comme Early-RETI libère `o_dma_int` pour toute copie `zxnDMA` interruptible via `NextReg 0xCE` (y compris mémoire-à-mémoire), bornez les rafales DMA à la marge du FIFO RX sans contrôle de flux et ne mélangez jamais IM2 UART0 avec DMA UART0. Sous `DI`, activez `NextReg 0xC6` **avant** de drainer les octets résiduels, puis vérifiez à la fois `CF=1` (anneau plein) et `uart_rx_errors != 0`.
- **AY-3-8912 :** s'exécute interruptions coupées et revient avec `EI`. Code et pile doivent se trouver en RAM sans contention.

---

## Dépannage

- **Les lectures restent bloquées après une rafale sur Next :** une erreur d'overflow ou de trame est mémorisée dans `uart_rx_errors`. Appelez `uart_flush` ou `uart_flush_budget` (ou `uart_init`) ; `uart_read` bloque volontairement tout flux corrompu jusqu'à remise à zéro.
- **DMA TX envoie des données corrompues ou répétées sur Next :** limitation réelle du silicium `3.02.04` sur `zxnDMA -> 0x133B`. Remplacez DMA TX par `uart_write_block_fast` ou `uart_write`.
- **Hardware IM2 s'arrête après le premier paquet ou se fige au réarmement :** activez `NextReg 0xC6` **avant** de drainer les octets résiduels, conservez `uart_im2_early_reti` et vérifiez à la fois `uart_rx_errors != 0` (masquez RX et appelez `uart_flush`) et `CF=1` au réarmement.
- **TX semble prêt ou des octets aléatoires arrivent sur 48K Classic (`divMMC`) :** un bus `#FC3B`/`#FD3B` sans ESP connecté renvoie des octets écran/attributs. Bornez les attentes initiales et exigez une ligne complète `OK\r\n`.
- **Trames 9600 bauds corrompues sur AY :** vérifiez que les interruptions ne retardent pas les lectures, que code et pile sont en RAM non contendue et que l'ESP est déjà configuré en `9600,8,1,0,2` (`uart_esp_set_9600` écrit dans la flash de l'ESP).

---

## Tests et vérification matérielle

Lancez toute la suite automatisée (`sjasmplus`, `z88dk-z80asm` et `z80==1.2.0` requis ; `zcc` pour les bindings C) :

```sh
python -m unittest discover tests
```

Rapports et sondes sur matériel réel :
- [Comparatif matériel divMMC](docs/divmmc-ab.md) (`48` vs `95` frames à `3,5 MHz`). [Scrutation du registre d’état le 3 décembre](docs/divmmc-ab.md#status-polling-comparison-2026-12-03) (`48`/`48`). [Boucles compacte et rapide](docs/divmmc-ab.md#fast-duplex-on-divtiesus-2026-12-12) (`8,301` → `9,654 kB/s` par sens).
- [Sonde de télémétrie Next](docs/next-probe.md) et [batterie en un lancement](docs/next-batch.md) (`44/44` cas + `5 min` duplex à `115200` et `2 Mbaud`).
- [CHANGELOG.md](CHANGELOG.md) pour les mesures par révision, y compris Phases 2/3 sur Next `3.02.04` (`80,0 KiB/s` `ring256`, `zxnDMA` RX, IM2 Early-RETI `3/3`).

---

## Structure du dépôt et origines

| Chemin | Rôle |
|---|---|
| `src/` | Noyaux Z80, feuilles optionnelles, inclusions auto-dimensionnées `*_auto.inc`, tables de baudios et fichiers d'état `*_vars.inc` |
| [bindings/z88dk/](bindings/z88dk/README.md) | En-tête `uartzx.h`, listes de modules `uartzx_<backend>.lst` pour des bibliothèques qui ne lient que l'appelé, et wrappers mono-objet `uartzx_<backend>.asm` (`sccz80`, `zsdcc`) |
| `examples/` | [classic_uart.inc](examples/classic_uart.inc), [divmmc_duplex.inc](examples/divmmc_duplex.inc), [divmmc_duplex_shared.inc](examples/divmmc_duplex_shared.inc), [next_flow_uart.inc](examples/next_flow_uart.inc), [next_im2_rx.inc](examples/next_im2_rx.inc), [game_frame_loop.inc](examples/game_frame_loop.inc), [receive_once.inc](examples/receive_once.inc), sources des sondes |
| `docs/` | [design.md](docs/design.md), [integration.md](docs/integration.md), [dependency-integration.md](docs/dependency-integration.md), [baseline-review.md](docs/baseline-review.md), [sources.md](docs/sources.md), [external-comparisons.md](docs/external-comparisons.md), rapports matériels |
| `tools/` | `compare_ports.py` (test de non-régression port/T-state), `next_probe.py` (collecteur NEX) |
| `tests/` | Parité d'assemblage, modèles UART fondés sur le HDL, temporisation des interruptions, bindings C, modularité et README |
| [CHANGELOG.md](CHANGELOG.md) | Historique des versions et campagnes matérielles |

UartZX réunit les pilotes UART de [NetManZX](https://github.com/IgnacioMonge/NetManZX) (dérivé de [netman-zx](https://github.com/nihirash/netman-zx) d'Alex Nihirash), [BridgeZX](https://github.com/IgnacioMonge/BridgeZX), [SpecTalkZX](https://github.com/IgnacioMonge/spectalkzx), [BitStream](https://github.com/IgnacioMonge/BitStream) et NetChessZX, vérifiés d'après le HDL publié de [ZX-Uno](https://github.com/mcleod-ideafix/zxuno_spectrum_core), [divTIESUS](https://github.com/anarsoul/divtiesus_maple) et [ZX Spectrum Next](https://gitlab.com/SpectrumNext/ZX_Spectrum_Next_FPGA).

---

## Licence

[MIT](LICENSE) : libre d'utilisation, modification et diffusion dans tout projet, en conservant la notice de copyright.

Une exception à vérifier avant d'en dépendre : le code de réception temporisée dans `src/ay_core.inc` provient de [netman-zx](https://github.com/nihirash/netman-zx) d'Alex Nihirash, via NetManZX. Ses boucles d'attente du bit de start, de confirmation et d'attente du second octet restent quasi inchangées, et les boucles d'envoi/échantillonnage réécrites le 2026-11-22 reproduisent exactement son minutage T-state pour T-state et en restent donc dérivées. `netman-zx` ne publie pas de fichier de licence (vérifié le 2026-11-16 au commit `9cd6173`), et aucune licence ni autorisation de son auteur pour ce code n'est enregistrée dans ce dépôt.
