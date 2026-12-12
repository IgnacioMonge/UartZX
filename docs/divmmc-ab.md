# divTIESUS hardware comparisons

The December 1 snapshot compares separate and interleaved I/O. The
[December 3 runs](#status-polling-comparison-2026-12-03) compare two ways
of polling status. The [December 12 run](#shared-selection-on-divtiesus-2026-12-12)
compares the two interleaved duplex routines.

## One-launch divTIESUS duplex comparison

Open the prepared `UARTAB.SNA` once in the esxDOS NMI browser on a Classic
Spectrum running at 3.5 MHz. Its ESP must already be on the PC's Wi-Fi network
and respond to AT at 115200 baud. The PC collector must be listening before
launch. The snapshot uses the Classic ports and leaves CPU speed alone.

The two legs share one transparent TCP connection. Each transfers 8192 bytes
in each direction, with the same two independent deterministic binary patterns
in both legs. Both call `divmmc_duplex_send` for 64 chunks of 128 TX bytes.
In the default comparison, A has zero RX room and starts reading after TX
goes idle. B offers 128 RX slots per chunk and drains the tail after TX.
Both start on a frame interrupt with the first RX byte already held by CTS.
The Spectrum stops its timer after the last TX byte leaves the UART and the
complete RX buffer has been collected. Setup, verification and reporting are
outside the timed interval. The measurement resolution is one video frame
(approximately 20 ms on PAL).

The Spectrum compares the complete RX buffer, the PC compares the complete TX
stream, and both check the boundaries after the payload. B must receive data
during transmission. The PC accepts the result after both acknowledgements
and a clean end of stream. `resultado.json` contains both frame counts, the
overlap count and the percentage reduction in elapsed time, `100 × (A−B)/A`.
A negative value means B took longer. On an error the report is invalid and
contains no gain. The Spectrum shows frame counts and a final green/red border.

## Hardware result, 2026-12-01

On the 3.5 MHz Spectrum with divTIESUS at 115200 baud, the collector accepted
both phases of the same run. Each phase transferred 8192 bytes in each
direction. Both endpoints received exactly the expected byte sequence.

| Phase | Elapsed frames | RX bytes collected during TX |
|---|---:|---:|
| A, separate | 95 | 0 |
| B, interleaved | 48 | 8192 |

Interleaving saved 47 frames (49.47% of A's elapsed time) for this simultaneous
two-way workload. Both phases used the same TX entry. The measured difference
comes from allowing the sender to collect incoming bytes during transmission.
Snapshot SHA-256: `5ea95c0d026df6abac7831c342914df33f2550ee49708c593a3ad3bdfc019d01`.
The [PC collector report](results/divmmc-ab-2026-12-01.json) records the frame
counts and byte checks for this run.

## Status polling comparison, 2026-12-03

The Classic divTIESUS ran separate RX, TX and duplex comparisons in RAM at
115200 baud. Each direction used an A–B–B–A sequence and 8192 bytes per active
direction in each pass. A used the existing routines. B kept the UART status
register selected while waiting and reused status samples where possible.
All 12 RAM passes verified the expected bytes.

| Workload | Frames in A–B–B–A order | A (kB/s) | B (kB/s) | Gain (kB/s) |
|---|---|---:|---:|---:|
| RX | 43, 43, 43, 43 | 9.526 | 9.526 | 0 |
| TX | 49, 48, 48, 49 | 8.359 | 8.533 | 0.174 |
| Duplex, per direction | 48, 48, 48, 48 | 8.533 | 8.533 | 0 |

Rates use nominal 50 Hz timing. The TX difference was one frame in each
pair, below the 1–2 kB/s target. The campaign closed without adopting B.
The result applies to this candidate and hardware configuration.

The first launch confirmed the 262144-byte BridgeZX write to SD in 37.797 s.
It ended with 13 of 14 passes verified. The display made the direction change
ambiguous, and the PC received no file from the SD. A second launch exceeded
the agreed limit of one physical session. It repeated just the two storage
passes with clearer status messages. The write took 35.688 s. The video
showed the sender finish its SD read and CRC pass, display `CONECTANDO`, and
fail before sending the file. The failing setup step and SD-to-PC throughput
remain unknown. The repeat narrowed the BridgeZX failure and left the UART
decision unchanged.

## Comparing the duplex routines

Use `--shared` on `prepare` for a direct comparison. Both legs now offer
128 RX slots per 128 TX bytes. A uses [standard duplex](../examples/divmmc_duplex.inc)
and B uses [shared selection](../examples/divmmc_duplex_shared.inc).
The choice is made before timing. The collector requires RX during TX in
both legs and records `standard-vs-shared` in `run.json` and `resultado.json`.
The historical tests above used different comparisons.

```powershell
& 'C:/Program Files/Python311/python.exe' tools/divmmc_ab.py prepare work/divmmc-shared --shared --client-root C:/dev/BridgeZXadv
& 'C:/Program Files/Python311/python.exe' tools/divmmc_ab.py serve work/divmmc-shared
```

## Shared selection on divTIESUS, 2026-12-12

The physical Spectrum ran the `--shared` comparison from `194763a` at
3.5 MHz and 115200 baud. In both phases, the Spectrum collected all 8192 RX
bytes during TX. Both endpoints verified the exact payloads and boundaries.

| Duplex routine | Code | Model frames | Hardware frames | Hardware kB/s per direction |
|---|---:|---:|---:|---:|
| A, standard | 63 B | 49 | 48 | 8.533 |
| B, shared selection | 112 B | 44 | 48 | 8.533 |

The [PC collector report](results/divmmc-ab-2026-12-12.json) records a 0%
reduction in elapsed frames. Rates assume nominal 50 Hz timing. One run at
one-frame resolution cannot resolve sub-frame differences or establish why
the model predicted a gain. Use the standard routine on this setup. It saves
49 bytes with the same measured throughput.

## Preparing the PC

The host helper needs Python 3 and sjasmplus for assembly. For example, from
the repository root on Windows:

```powershell
& 'C:/Program Files/Python311/python.exe' tools/divmmc_ab.py prepare work/divmmc-ab --client-root C:/dev/BridgeZXadv
& 'C:/Program Files/Python311/python.exe' tools/divmmc_ab.py serve work/divmmc-ab
```

The first command creates a new run directory with the snapshot and its matched
manifest. It selects the PC's LAN address from the route to the registered
`divtiesus`; an explicit `--peer` also works. The second waits for that device
on TCP 6146. Copy only `UARTAB.SNA` to the Spectrum. Exit BridgeZX before
opening the snapshot. The test uses volatile ESP UART/transport configuration,
exits passthrough and closes the diagnostic connection. CTS stays enabled.
The escape and shutdown sequence follows the
[Espressif ESP8266 TCP client example](https://docs.espressif.com/projects/esp-at/en/release-v2.2.0.0_esp8266/AT_Command_Examples/TCP-IP_AT_Examples.html).
