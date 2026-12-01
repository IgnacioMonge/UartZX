# One-launch divTIESUS duplex comparison

Open the prepared `UARTAB.SNA` once in the esxDOS NMI browser on a Classic
Spectrum running at 3.5 MHz. Its ESP must already be on the PC's Wi-Fi network
and respond to AT at 115200 baud. The PC collector must be listening before
launch. The snapshot uses the Classic ports and leaves CPU speed alone.

The two legs share one transparent TCP connection. Each transfers 8192 bytes
in each direction, with the same two independent deterministic binary patterns
in both legs. Both call `divmmc_duplex_send` for 64 chunks of 128 TX bytes.
In A the caller gives it zero RX room and starts reading after TX goes idle.
In B it offers room for 128 RX bytes per chunk and drains the tail after TX.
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
