# Hardware and timing

Before changing driver timing, baud rates, hardware tests, benchmarks or
their documentation, read the [hardware reference](docs/hardware.md)
([español](docs/hardware.es.md)). Identify the host, board, core and UART
before choosing test parameters.

- Stock ZX Spectrum CPUs have a fixed clock. Use 3.5 MHz nominal for the
  Classic benchmark and the documented model clock for cycle-accurate work.
  Never assign 7, 14 or 28 MHz to a stock ZX. A divMMC cannot select CPU speed.
- On the Next, distinguish CPU speed (NextReg `#07`) from the UART reference
  clock (`#11` video timing). Check the PCB, core and wiring before assuming
  RTS/CTS support. Check for a separate UART on divMMC cards.
- Label injected delays as stress cases. Keep simulated cycles, measured
  hardware results and calculated wire times separate. When changing a
  hardware assumption, verify it against the relevant manual or HDL and
  update both versions of the reference with the source and test limits.
