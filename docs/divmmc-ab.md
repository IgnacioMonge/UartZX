# divTIESUS hardware comparisons

The [fast duplex loop](#fast-duplex-on-divtiesus-2026-12-12) reached
**9.654 kB/s per direction** on a physical divTIESUS, up from 8.301.
The December 1 snapshot compares separate and interleaved I/O. The
[December 3 runs](#status-polling-comparison-2026-12-03) compare two ways
of polling status. The [first December 12 comparison](#shared-selection-on-divtiesus-2026-12-12)
and [sub-frame diagnostic](#sub-frame-result-2026-12-12) document the
earlier 112 B loop.

## One-launch divTIESUS duplex comparison

Open the prepared `UARTAB.SNA` once in the esxDOS NMI browser on a Classic
Spectrum. Record the [fixed clock of the model](hardware.md#classic-zx).
The reports use a nominal 3.5 MHz. Its ESP must already be on the PC's Wi-Fi network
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

Use `--shared` on `prepare` for a direct comparison. Both legs offer
128 RX slots per 128 TX bytes. A uses [standard duplex](../examples/divmmc_duplex.inc)
and B uses [fast duplex](../examples/divmmc_duplex_shared.inc).
The choice is made before timing. The collector requires RX during TX in
both legs. For compatibility the filename, option and `standard-vs-shared`
identifier in `run.json` and `resultado.json` retain the original name.
Use the [single-launch diagnostic](#single-launch-diagnostic) for timing
below one frame and a record of the exact source used.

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
the model predicted a gain. This comparison favoured A for its 49 B saving.
The [later fast loop](#fast-duplex-on-divtiesus-2026-12-12) supersedes this B.

## Single-launch diagnostic

[The diagnostic snapshot](../examples/divmmc_diag.asm) runs twelve windows
on one TCP connection. It uses the two existing routines unchanged. RX and TX
are relative to the Spectrum. A complete run checks 81,920 payload bytes in
each direction, excluding control records.

| IDs | Work on the Spectrum | Evidence |
|---|---|---|
| 00 | Receive 7680 B, then probe 512 B | Bulk time and 511 intervals to the next RX-ready indication |
| 01–08 | Send and receive 8192 B per window in 128 B calls | Four matched pairs in AB, BA, BA, AB order, each with a different payload |
| 09–10 | Send and receive 4096 B per window | 32 calls per routine with varying TX lengths and RX capacities, including zero, followed by a drain |
| 11 | Send 7680 B, then probe 512 B | Bulk time and 512 intervals until TX busy clears |

Use Python 3.11 with the project's `z80` emulator, Git, sjasmplus and the
BridgeZX client. Start from the repository root with a fresh directory.

```powershell
$py = 'C:/Program Files/Python311/python.exe'
& $py -B tools/divmmc_diag.py prepare work/diag --client-root C:/dev/BridgeZXadv
& $py -B tests/test_divmmc_diag.py work/diag work/diag-preflight
& $py -B -u tools/divmmc_diag.py serve work/diag
```

The preflight boots the exact SNA in emulation using a local socket. Proceed
only after `SNA validated`. Wait for `LISTO` on TCP 6146. Transfer only
`work/diag/imagen/DIAG.SNA` to the registered Classic `divtiesus` via
BridgeZX. The filename may change. Exit `.brzx` and open the
snapshot once from the esxDOS NMI browser. Leave it running until the
border turns green or red. The probe uses volatile ESP settings at
115200 baud, 8N1 with CTS. It attempts to leave transparent mode and close
the socket. On failure, record the displayed stage, ACK, C7 and OP. The PC
can confirm the received records even if the Spectrum fails during cleanup.

Open `work/diag-informe/informe/informe.html` locally. That subdirectory also
contains the public JSON and three CSV tables. Git ignores the documented
`work/diag*` and `work/divmmc-*` directories. Keep the parent directories
private. They include the personalized snapshot, network configuration,
raw TCP streams, journal, setup transcript, sources, symbols and SHA-256
checksums. To recalculate from the capture on the same host without a network,
use the bundled reader and a fresh output directory.

```powershell
& $py -B work/diag/lector/divmmc_diag.py analyze work/diag work/diag-replay
```

The Spectrum calibrates before and after the run. The report uses whole
frames plus a 50 T residual count when calibration holds, or a one-frame
uncertainty when only the frame clock is usable. Seconds assume 3.5 MHz.
The PC records its own TCP timeline. IRQ-affected and open-ended samples
stay separate. Replaying the archived code with the original 304 T model
and measured RX, TX or both schedules tests sensitivity to each assumption.
Status polling cannot resolve the electrical CTS edge or isolate Wi-Fi delay.

Keep A unless the capture and pressure calls pass, all four lower bounds
for B's throughput gain are positive and their median reaches 1 kB/s per
direction. The report reads both code sizes from the archived symbols.
A partial capture can locate a fault but cannot justify replacing A.

## Sub-frame result, 2026-12-12

**The original 112 B loop gained 0.959% per direction.** On this Classic
divTIESUS that was below the predetermined 1 kB/s threshold for spending
49 more bytes. This was one physical launch
of `DUX1212.SNA`. The [public record](results/divmmc-diag-2026-12-12.json)
keeps the measurements separate from the offline estimates.

The PC validated all 12 windows, 81,920 B each way, all acknowledgements and
a clean EOF in 26.906 s. The operator saw `PASS · ACK 0B · C7 00 · OP 09`.
The ESP reported AT 1.7.4.0 and `+UART_CUR:115273,8,1,0,2` after the request
for 115200 baud. Both calibrations gave 70,900.9375 T/frame and 1416 residual
counts at the start. Time in seconds assumes the declared 3.5 MHz. The frame
period in T-states does not establish the oscillator frequency in Hz.

That period is about 7 T short. The tool of that day charged 96 T for the frame
interrupt, whose path takes 106 T. With the full charge the same raw count,
32,367, gives 70,908 T, the 228 × 311 T of the 128 and +3 families. The
tables here and in the next section keep the figures as published: the
difference is 0.01%, about 350 T in 48 frames.

| 8192 B each way | Frames | Residual | Time in T-states | Nominal ms | kB/s per direction |
|---|---:|---:|---:|---:|---:|
| A, standard | 48 | 404 | 3,453,845 ± 924 | 986.813 | 8.3015 |
| B, shared | 48 | 1060 | 3,421,045 ± 924 | 977.441 | 8.3811 |

Each of the four pairs (AB, BA, BA, AB) saved 32,800 T, about 9.371 ms.
This explains the apparent tie at whole-frame resolution. The throughput
gain was 0.07959 kB/s per direction, bounded by 0.07511 and 0.08408 under
the timing assumptions. The two routines collected all RX bytes during TX.
Neither required a retry. The timed 7680 B portions of the unidirectional
windows reached 9.224 kB/s RX and 9.527 kB/s TX.

Both pressure windows received 2420 B during the calls and drained 1676 B.
All eight calls with zero RX room left the pending byte held. The largest
observed stack use in the window records was 20 B. The PC regenerated the
original report byte for byte from the sealed archive.

### Why the 304 T model overestimates B

There were 508 clean samples per direction after excluding three RX and
four TX samples affected by interrupts. No sample reached the polling limit.
In each direction 63 samples exclude a 304 T delay. Under a constant-delay
hypothesis the intersection of clean intervals is (307, 312] T for both RX
and TX. This intersection constrains a model. Individual electrical edges
remain unobserved.

Replaying the archived code shows a critical status read 306 T after B's
first TX write. With TX available at 304 T, the read returns `#80` and B
pairs the next input and output in a 382 T loop. With a 308 T delay it
returns `#C0`. B consumes RX, takes the separate TX path and settles at
416 T per pair. A stays at 420 T. The resulting 4 T difference is consistent
with the observed 32,800 T over 8192 pairs.

An **exploratory** offline sweep used 70,901 T/frame, RX ready and TX idle
on entry. All 25 combinations of integer RX and TX delays from 308 through
312 T reproduced the eight duplex windows within the timing bounds. Ten
also reproduced both pressure windows and overlap, with TX at 308 or 309 T
and RX anywhere in the range. A was already within tolerance under the
original model. The sweep cannot uniquely attribute the cause to the UART,
CTS or the ESP. This pointed to the timing of B's status read. Gaining
1 kB/s over A at the nominal clock would require at most
376.3 T per pair on average, including dispatch and interrupts.

## Fast duplex on divTIESUS, 2026-12-12

**Use B for sustained duplex on this setup.** The new
[157 B loop](../examples/divmmc_duplex_shared.inc) checks RX and TX at
different points in each iteration. A remains available for applications
that need the 63 B footprint. Both expose the same
[calling convention](integration.md#interleaving-divmmc--zx-uno-rx-and-tx).
The linked file has a later change in its retry path, made on 2026-12-19 and
tested only in emulation.

One physical launch of `DFAST12.SNA` compared both routines on a Classic
divTIESUS at nominal 3.5 MHz with the ESP set to 115200 baud, 8N1 and CTS.
The [public result](results/divmmc-fast-2026-12-12.json) records the source
and snapshot hashes, clock calibration, all windows and all four pairs.
The PC verified 81,920 bytes each way, every record and a clean EOF in
26.330 s. The display showed `ACK 0B · C7 00 · OP 09`. Replaying the sealed
capture reproduced the report byte for byte.

| Workload | Frames | Residual | Time in T-states | Nominal ms | kB/s per direction |
|---|---:|---:|---:|---:|---:|
| A, 8192 B each way | 48 | 404 | 3,453,845 ± 924 | 986.813 | 8.3015 |
| B, 8192 B each way | 41 | 158 | 2,969,838 ± 819 | 848.525 | 9.6544 |
| A, pressure, 4096 B each way | 34 | 850 | 2,438,932 ± 714 | 696.838 | 5.8780 |
| B, pressure, 4096 B each way | 31 | 1164 | 2,210,529 ± 669 | 631.580 | 6.4853 |

All four pairs (AB, BA, BA, AB) saved 138.288 ms each. Throughput rose by
**16.30%** per direction and elapsed time fell by 14.01%. The gain was
1.3529 kB/s per direction, with timing bounds of 1.3480 to 1.3578 kB/s.
Even the lower bound exceeded the 1 kB/s target. Both routines received
all 8192 B during TX with zero retries and zero partial reads. Under
pressure, throughput rose by **10.33%**. Each routine received 2420 B
inside the calls and drained 1676 B afterward. All eight calls with no
free RX slot left the byte held. The diagnostic used at most 18 B of stack
in the duplex windows and 20 B over the entire run.

The pre- and post-run calibrations agreed at 70,900.9375 T/frame, which is
70,908 T with the [whole interrupt counted](#sub-frame-result-2026-12-12). In each
direction 508 clean samples again gave (307, 312] T under a constant-delay
assumption. The previous loop polled 306 T after writing. In the new steady
path the model polls RX 318 T after reading and TX 315 T after writing.
The loop takes 361 T per pair. Including dispatch and interrupts, the
hardware averaged 362.53 T per pair, down from A's 421.61 T. All 25 fixed
delay combinations from 308 through 312 T per direction predicted 9.654
kB/s at 70,901 T/frame with RX ready and TX idle on entry.

These are simultaneous UART payload rates. The test excludes filesystem
work, compression and application framing. A transfer that waits for a
reply after each send needs its own application measurement.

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
