"""Offline sensitivity replay of the archived DIAG.SNA (stdlib + z80 only)."""

import hashlib
import itertools
import re
from pathlib import Path


FRAME = 69888
BYTE_T = 304
LIMIT_T = 35_000_000
SCENARIOS = {
    "original": (),
    "tx_calibrated": ("tx",),
    "rx_calibrated": ("rx",),
    "both_calibrated": ("tx", "rx"),
}


def _samples(samples):
    schedules, summary = {}, {}
    for direction in ("rx", "tx"):
        rows = [s for s in samples if s.get("direction") == direction]
        usable = []
        for sample in rows:
            lo, hi = sample.get("lo_t"), sample.get("hi_t")
            if (
                not sample.get("irq")
                and not sample.get("censored")
                and isinstance(lo, int)
                and isinstance(hi, int)
                and 0 <= lo <= hi
            ):
                usable.append((lo, hi))
        schedules[direction] = usable
        # The last unsuccessful poll gives an open lower bound.
        low = max((lo + 1 for lo, _ in usable), default=1)
        high = min((hi for _, hi in usable), default=0)
        summary[direction] = {
            "fixed_service_t": [low, high] if low <= high else None,
            "exclude_baseline": sum(not lo < BYTE_T <= hi for lo, hi in usable),
            "total": len(rows),
            "used": len(usable),
            "irq": sum(bool(s.get("irq")) for s in rows),
            "censored": sum(bool(s.get("censored")) for s in rows),
            "intervals_t": [list(pair) for pair in usable],
        }
    return schedules, summary


class _Run:
    def __init__(self, ram, symbols, window, delays, endpoint, phases):
        import z80

        self.m = z80.Z80Machine()
        self.m.set_memory_block(0x4000, ram)
        self.m.pc = symbols["pressure_begin" if window["id"] in (9, 10) else "duplex_begin"]
        self.m.ix = symbols[
            "shared.divmmc_duplex_send" if window["variant"] == "B" else "divmmc_duplex_send"
        ]
        self.m.sp, self.m.i, self.m.iy = 0xFEE0, 0xF1, 0
        self.m.iff1 = self.m.iff2 = True
        # z80 1.2 exposes IM only through its writable state view.
        self.m._Z80State__int_mode[0] = 2
        self.m.set_get_int_vector_callback(lambda: 0xFF)
        self.m.memory[symbols["phase"]] = window["id"]
        self.m.memory[symbols["rx_limit"]] = 0xE0 if window["id"] in (9, 10) else 0xF0
        for name, value in (("ticks", 0), ("since", 0), ("epoch", 0), ("limit", 500)):
            if name in symbols:
                address = symbols[name]
                self.m.memory[address : address + 2] = value.to_bytes(2, "little")
        self.symbols, self.delays, self.endpoint = symbols, delays, endpoint
        self.elapsed, self.start = 0, self.m.frame_tick
        self.reg = 0
        self.rx_count = self.tx_count = 0
        self.rx_total = 4096 if window["id"] in (9, 10) else 8192
        self.rx_data = bytes(self.m.memory[0xB000 : 0xB000 + self.rx_total])
        self.rx_at = phases[0] * delays["rx"][0][endpoint]
        self.busy_until = phases[1] * delays["tx"][0][endpoint]
        self.counts = dict(
            port_reads=0, port_writes=0, status_reads=0, busy_status_reads=0, irq=0, irq_ack_t=0
        )
        self.errors = []
        self.drain_start = None
        self.m.set_input_callback(self.inp)
        self.m.set_output_callback(self.out)
        self.m.set_breakpoint(symbols["timed_end"])
        for name in ("wire_idle", "tail"):
            if name in symbols:
                self.m.set_breakpoint(symbols[name])

    def clock(self):
        return self.elapsed + (self.m.frame_tick - self.start) % 100_000

    def delay(self, direction, index):
        values = self.delays[direction]
        return values[index % len(values)][self.endpoint]

    def inp(self, port):
        self.counts["port_reads"] += 1
        if port != 0xFD3B:
            return 0xFF
        now = self.clock()
        ready = self.rx_count < self.rx_total and now >= self.rx_at
        if self.reg == 0xC7:
            busy = now < self.busy_until
            self.counts["status_reads"] += 1
            self.counts["busy_status_reads"] += busy
            return (0x80 if ready else 0) | (0x40 if busy else 0)
        if self.reg == 0xC6:
            if not ready:
                self.errors.append("DATA read without RX ready")
                return 0
            value = self.rx_data[self.rx_count]
            self.rx_at = now + self.delay("rx", self.rx_count)
            self.rx_count += 1
            return value
        return 0xFF

    def out(self, port, value):
        self.counts["port_writes"] += 1
        if port == 0xFC3B:
            self.reg = value
        elif port == 0xFD3B and self.reg == 0xC6:
            now = self.clock()
            if now < self.busy_until:
                self.errors.append("DATA write while TX busy")
            self.busy_until = now + self.delay("tx", self.tx_count)
            self.tx_count += 1

    def advance(self, operation):
        self.start = self.m.frame_tick
        operation()
        self.elapsed += (self.m.frame_tick - self.start) % 100_000
        self.start = self.m.frame_tick

    def run(self):
        end = self.symbols["timed_end"]
        while self.m.pc != end:
            if self.elapsed >= LIMIT_T:
                raise ValueError(f"replay exceeded {LIMIT_T} T at {self.m.pc:04x}")
            self.m.ticks_to_stop = FRAME - self.elapsed % FRAME
            self.advance(self.m.run)
            if self.m.pc in {self.symbols.get("wire_idle"), self.symbols.get("tail")}:
                if self.drain_start is None:
                    self.drain_start = self.elapsed
                self.m.clear_breakpoint(self.m.pc)
            if self.m.ticks_to_stop == 0 and self.m.pc != end and self.m.iff1:
                before = self.elapsed
                self.advance(self.m.on_handle_active_int)
                self.counts["irq"] += 1
                self.counts["irq_ack_t"] += self.elapsed - before
            if self.errors:
                raise ValueError(self.errors[0])
        ports = self.counts["port_reads"] + self.counts["port_writes"]
        self.counts.update(
            cpu_t=self.elapsed,
            port_t_estimate=12 * ports,
            non_port_t_estimate=self.elapsed - 12 * ports,
            retry_samples_estimate=self.counts["busy_status_reads"],
            rx_bytes=self.rx_count,
            tx_bytes=self.tx_count,
            drain_t=None if self.drain_start is None else self.elapsed - self.drain_start,
        )
        address = self.symbols.get("overlap")
        overlap = (
            int.from_bytes(self.m.memory[address : address + 2], "little")
            if address is not None
            else None
        )
        return dict(
            elapsed_t=self.elapsed,
            frames=self.elapsed / FRAME,
            overlap=overlap,
            counters=self.counts,
        )


def replay(folder: Path, windows: list[dict], samples: list[dict]) -> dict:
    """Return estimates; never infer finite waiting times from censored tails.

    Interval endpoints and initial phase endpoints are sensitivity experiments,
    not guaranteed extrema of a nonlinear polling program. The first experiment
    supplies elapsed_t; no interval midpoint is treated as an observed edge.
    """
    schedules, summary = _samples(samples)
    result = dict(
        status="unavailable",
        model={"byte_t": BYTE_T, "frame_t": FRAME},
        sample_summary=summary,
        windows=[],
        hypothesis_accepted=None,
        limitations=[
            "Estimates from archived Z80 code; no ULA contention or electrical trace.",
            "Ordered uncensored samples repeat cyclically; unobserved tails remain unknown.",
            "IRQ-tagged samples excluded from service calibration; emulator generates IM2 IRQs.",
            "Endpoint envelopes are sensitivity ranges, not rigorous uncertainty bounds.",
            "No cause accepted: pressure, order and measurement uncertainty require independent evidence.",
        ],
    )
    try:
        image = (folder / "imagen/DIAG.SNA").read_bytes()
        if len(image) != 27 + 49152:
            raise ValueError("DIAG.SNA must be a 48K SNA")
        symbols = {
            name: int(value, 16)
            for name, value in re.findall(
                r"^(\S+):\s+EQU\s+0x([0-9a-fA-F]+)\s*$",
                (folder / "imagen/diag.sym").read_text(encoding="utf-8"),
                re.M,
            )
        }
        for name in (
            "duplex_begin",
            "timed_end",
            "divmmc_duplex_send",
            "shared.divmmc_duplex_send",
            "phase",
            "rx_limit",
        ):
            if name not in symbols or not 0x4000 <= symbols[name] <= 0xFFFF:
                raise ValueError(f"missing or invalid replay symbol: {name}")
        import z80  # noqa: F401
    except (OSError, ValueError, ImportError) as error:
        result["error"] = str(error)
        return result
    a, b = symbols["divmmc_duplex_send"], symbols["shared.divmmc_duplex_send"]
    end = symbols.get("last_text", 0)
    if a < b < end <= 0x10000:
        result["routine_bytes"] = {"A": b - a, "B": end - b}
    result["image_sha256"] = hashlib.sha256(image).hexdigest()
    cache = {}
    complete = True
    for window in windows:
        row = dict(
            id=window["id"],
            variant=window["variant"],
            measured_t=window.get("time_t"),
            measured_frames=window.get("frames"),
            measured_overlap=window.get("overlap"),
            scenarios={},
        )
        result["windows"].append(row)
        for name, calibrated in SCENARIOS.items():
            entry = {"status": "unavailable", "limitations": []}
            row["scenarios"][name] = entry
            missing = [direction for direction in calibrated if not schedules[direction]]
            if window["id"] not in range(1, 11) or window["variant"] not in ("A", "B"):
                entry["error"] = "no duplex prediction for this window"
                continue
            if missing:
                entry["error"] = "no eligible service samples: " + ", ".join(missing)
                complete = False
                continue
            delays = {
                d: schedules[d] if d in calibrated else [(BYTE_T, BYTE_T)] for d in ("rx", "tx")
            }
            experiments = []
            choices = itertools.product((0, 1), repeat=3) if calibrated else [(0, 0, 0)]
            try:
                for endpoint, rx_phase, tx_phase in choices:
                    phases = (rx_phase, tx_phase)
                    key = (
                        window["variant"],
                        window["id"] in (9, 10),
                        tuple(pair[endpoint] for pair in delays["rx"]),
                        tuple(pair[endpoint] for pair in delays["tx"]),
                        rx_phase * delays["rx"][0][endpoint],
                        tx_phase * delays["tx"][0][endpoint],
                    )
                    if key not in cache:
                        cache[key] = _Run(
                            image[27:], symbols, window, delays, endpoint, phases
                        ).run()
                    experiments.append(
                        dict(
                            cache[key],
                            interval_endpoint=endpoint,
                            initial_phase_endpoints=list(phases),
                        )
                    )
            except (ValueError, KeyError) as error:
                entry["error"] = str(error)
                complete = False
                continue
            entry.update(
                experiments[0],
                status="ok",
                experiments=experiments,
                elapsed_t_bounds=[
                    min(e["elapsed_t"] for e in experiments),
                    max(e["elapsed_t"] for e in experiments),
                ],
            )
            overlaps = [e["overlap"] for e in experiments if e["overlap"] is not None]
            entry["overlap_bounds"] = [min(overlaps), max(overlaps)] if overlaps else None
            entry["error_t"] = (
                entry["elapsed_t"] - window["time_t"] if window.get("time_t") is not None else None
            )
            entry["error_overlap"] = (
                entry["overlap"] - window["overlap"]
                if overlaps and window.get("overlap") is not None
                else None
            )
            if calibrated:
                entry["limitations"] = [
                    "Cyclic empirical schedule; sensitivity endpoints only; censored tails not modeled."
                ]
    result["status"] = "ok" if complete else "partial"
    return result
