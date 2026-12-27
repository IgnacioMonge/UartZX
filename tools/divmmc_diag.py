"""One hardware capture with the Classic UART. Prepare, collect or replay offline."""

import argparse
import binascii
import hashlib
import ipaddress
import json
import os
import queue
import secrets
import shutil
import socket
import statistics
import struct
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORDER = ["RX", *"ABBABAAB", "A", "B", "TX"]
MASKS = [0, 0x11, 0x11, 0x37, 0x37, 0x69, 0x69, 0x96, 0x96, 0xAC, 0xAC, 0xD5]
B = [1, 255, 64, 192, 127, 129, 128, 128]
C = [0, 1, 16, 127, 128, 129, 254, 255]
PRESSURE = [(b, C[(i + shift) % 8]) for shift in range(0, 8, 2) for i, b in enumerate(B)]
RECORD = struct.Struct("<10H")
SNAP = struct.Struct("<HHBBBBHBB")
CAL = struct.Struct("<6H")


def spec(i):
    n = 4096 if i in (9, 10) else 8192
    return dict(
        id=i,
        variant=ORDER[i],
        mask=MASKS[i],
        rx=0 if i == 11 else n,
        tx=0 if i == 0 else n,
        extra={0: 2044, 9: 768, 10: 768, 11: 2048}.get(i, 0),
    )


def digest(data):
    return hashlib.sha256(data).hexdigest()


def crc(data):
    return binascii.crc_hqx(data, 0xFFFF)


def stamp(kind, token, i):
    row = spec(i) if i < 12 else dict(variant="-", mask=0, rx=0, tx=0)
    header = struct.pack(
        "<B8sBcBHH",
        1,
        bytes.fromhex(token),
        i,
        row["variant"][0].encode(),
        row["mask"],
        row["rx"],
        row["tx"],
    )
    tag = kind.encode("ascii")
    header += struct.pack("<H", crc(tag + header))
    return b"!" + tag + header.hex().upper().encode("ascii") + b"\n"


def template(direction):
    data = bytearray(hashlib.shake_256(b"UartZX/diag/1/" + direction.encode()).digest(8192))
    data[:256] = bytes(range(256))
    for pos in range(384, 8192, 128):
        data[pos - 3 : pos + 3] = bytes((0, 255, 85, 170, pos // 128, ord(direction[0])))
    return bytes(data)


def masked(data, mask):
    return bytes(v ^ mask for v in data)


def pattern(row, direction):
    return masked(template(direction)[: row[direction]], row["mask"])


def configuration(folder, token, bind, port):
    def db(name, data):
        return name + ": db " + ",".join(map(str, data)) + ",0"

    lines = [
        db("connect", f'AT+CIPSTART="TCP","{bind}",{port}\r\n'.encode()),
        db("title", f"UART DIAG {token[:8].upper()} 3.5 MHz".encode()),
        db("hello", stamp("H", token, 12)),
        db("hello_ack", stamp("Y", token, 12)),
        db("goodbye", stamp("E", token, 13)),
        db("goodbye_ack", stamp("Y", token, 13)),
        "pressure_table: db " + ",".join(str(n) for pair in PRESSURE for n in pair),
        "pressure_end:",
    ]
    rows = ["calendar:"]
    for i, name in enumerate(ORDER):
        row = spec(i)
        caption = f"{i:02}  " + (
            {"RX": "RECEPCION", "TX": "TRANSMISION"}.get(name)
            or ("PRESION " if i > 8 else "DUPLEX ") + name
        )
        lines.append(db(f"caption{i}", caption.ljust(26).encode()))
        for kind in "QDZRY":
            lines.append(db(f"tag{kind}{i}", stamp(kind, token, i)))
        for direction in ("rx", "tx"):
            if b"+++" in pattern(row, direction):
                raise ValueError("escape in payload")
        check = crc(masked(template("tx") + template("rx"), row["mask"]))
        routine = ("shared." if name == "B" else "") + "divmmc_duplex_send"
        rows += [
            f"    dw caption{i},tagQ{i},tagD{i},tagZ{i},tagR{i},tagY{i},{routine}",
            f"    dw {row['rx']},{row['extra']},{check}",
            f"    db {0xD0 + row['rx'] // 256},{row['mask']}",
        ]
    (folder / "diag_config.inc").write_text("\n".join(lines + rows) + "\n", encoding="ascii")
    for direction in ("rx", "tx"):
        (folder / f"{direction}.bin").write_bytes(template(direction))
    table = [binascii.crc_hqx(bytes([x]), 0) for x in range(256)]
    (folder / "crc.bin").write_bytes(bytes((x >> shift) & 255 for shift in (8, 0) for x in table))


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def prepare(folder, peer, bind=None, port=6146):
    peer = str(ipaddress.IPv4Address(peer))
    if not 0 < port < 65536:
        raise ValueError("invalid TCP port")
    if not bind:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
            route.connect((peer, port))
            bind = route.getsockname()[0]
    bind = str(ipaddress.IPv4Address(bind))
    token = secrets.token_hex(8)
    folder.mkdir(parents=True, exist_ok=False)
    build = folder / "imagen"
    build.mkdir()
    configuration(build, token, bind, port)
    for name in ("examples", "src"):
        (build / name).mkdir()
    for path in [
        ROOT / "examples/divmmc_diag.asm",
        *ROOT.glob("examples/divmmc_duplex*.inc"),
        *ROOT.glob("src/divmmc*.inc"),
        *ROOT.glob("src/send*.inc"),
    ]:
        shutil.copyfile(path, build / path.relative_to(ROOT))
    cmd = [
        "sjasmplus",
        "--nologo",
        "--msg=war",
        "--sym=diag.sym",
        "--lst=diag.lst",
        "-I.",
        "examples/divmmc_diag.asm",
    ]
    subprocess.run(cmd, check=True, cwd=build)
    image = (build / "DIAG.SNA").read_bytes()
    if len(image) != 49179:
        raise ValueError("invalid 48K image")
    meta = dict(
        version=1,
        token=token,
        peer=peer,
        bind=bind,
        port=port,
        utc=datetime.now(timezone.utc).isoformat(),
        image_sha256=digest(image),
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        assembler=subprocess.run(
            ["sjasmplus", "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        ).stdout.strip(),
        command=cmd,
        python=sys.version,
        windows=[spec(i) for i in range(12)],
        pressure=PRESSURE,
        cpu_hz=3500000,
        baud=115200,
        framing="8N1",
        cts=True,
    )
    write_json(folder / "manifest.json", meta)
    return meta


def checked(packet, length):
    if len(packet) != 2 * length + 5 or packet[-1:] != b"\n":
        raise ValueError("record size or terminator")
    data = binascii.unhexlify(packet[:-1])
    if crc(data[:-2]) != int.from_bytes(data[-2:], "little"):
        raise ValueError("record CRC")
    return data[:-2]


def compare(actual, expected):
    offsets = [i for i, (a, b) in enumerate(zip(actual, expected)) if a != b]
    diff = dict(n=len(actual), sha256=digest(actual), mismatches=len(offsets))
    if offsets:
        pos = offsets[0]
        area = slice(max(0, pos - 16), pos + 17)
        diff.update(
            first=pos, last=offsets[-1], expected=expected[area].hex(), observed=actual[area].hex()
        )
    return diff


def pressure(i, block):
    rows = []
    tx, rx = 0x9000, 0xD000
    for j, (b, c) in enumerate(PRESSURE):
        start = SNAP.unpack_from(block, j * 24)
        end = SNAP.unpack_from(block, j * 24 + 12)
        sent, got = end[0] - start[0], end[1] - start[1]
        held = c != 0 or (got == 0 and (not start[7] & 128 or bool(end[7] & 128)))
        ok = (
            start[:6] == (tx, rx, b, c, 0, 0)
            and 0 <= got <= c
            and sent == b
            and end[2:6] == (0, c - got, 0, 0)
            and held
        )
        rows.append(
            dict(
                id=i,
                group=j // 8 + 1,
                call=j + 1,
                b=b,
                c=c,
                tx=sent,
                rx=got,
                cf=end[4],
                tx_failed=end[5],
                zero_capacity_ok=held,
                valid=ok,
                pre_status=start[7],
                post_status=end[7],
                pre_tick=start[6],
                post_tick=end[6],
                pre_hl=start[0],
                pre_de=start[1],
                post_hl=end[0],
                post_de=end[1],
                post_b=end[2],
                post_c=end[3],
            )
        )
        tx, rx = end[:2]
    return rows


def intervals(i, block):
    for index, (first, last, minus_one, flags) in enumerate(struct.iter_unpack("4B", block)):
        direction = "rx" if i == 0 else "tx"
        # Times relative to the DATA strobe, including phase dither.
        start = 82 + 14 * (index % 8) if i == 0 else 77 + 16 * (index % 8)
        hi = (
            start
            if not minus_one
            else start + (37 if i == 0 else 42) + (minus_one - 1) * (33 if i == 0 else 43)
        )
        lo = 0 if not minus_one else start if minus_one == 1 else hi - (33 if i == 0 else 43)
        if flags & 2:
            lo, hi = hi, None
        yield dict(
            direction=direction,
            index=index,
            first=first,
            last=last,
            polls=minus_one + 1,
            irq=bool(flags & 1),
            censored=bool(flags & 2),
            lo_t=lo,
            hi_t=hi,
        )


def clock_data(calibrations, windows):
    # 35 T per full loop; 16 frame interrupts at 106 T each (19 to accept, 10
    # for the jump at 0xF2F2, 77 in isr). Entry and last iteration add from
    # -29 to 8 T in the emulator: take the middle.
    periods = [(c[0] * 35 + 16 * 106 - 10) / 16 for c in calibrations]
    p = statistics.mean(periods) if periods else 69888
    ref = statistics.mean(c[1] for c in calibrations) if periods else 0
    deviations = [
        abs((c[1] - c[k + 2]) * 50 - (26 * turns + 5))
        for c in calibrations
        for k, turns in enumerate((672, 1344, 2016, 2670))
    ]
    ur = (
        max(deviations, default=0)
        + 50
        + max((abs(c[1] - ref) * 50 for c in calibrations), default=0)
    )
    up = max((abs(v - p) for v in periods), default=0) + 15
    plausible = bool(periods) and all(68000 < v < 73000 for v in periods)
    fine = (
        len(periods) == 2
        and plausible
        and up < 25
        and ur < 300
        and all(0 < n <= 1460 for c in calibrations for n in c[1:])
        and all(0 < w["residual"] <= ref + 5 for w in windows)
    )
    for w in windows:
        w["time_t"] = p * w["frames"] + (ref - w["residual"]) * 50 if fine else p * w["frames"]
        w["error_t"] = w["frames"] * up + 2 * ur + 50 if fine else p
    return dict(
        valid=fine,
        frames_valid=plausible,
        cpu_hz=3500000,
        period_t=p,
        start_residual=ref,
        u_period=up,
        u_residual=ur,
        deviations=deviations,
        calibration=calibrations,
    )


def exchange(channel, manifest, data):
    token = manifest["token"]

    def recv(tag, size):
        return channel.receive(i, tag, size)

    def marker(kind):
        expected = stamp(kind, token, i)
        if recv(kind, len(expected)) != expected:
            raise ValueError(f"{i:02} incorrect {kind} boundary or session")

    def record(label, size):
        return checked(recv(label, size * 2 + 5), size)

    def send(kind, extra=b""):
        channel.send(i, kind, stamp(kind, token, i) + extra)

    def ack():
        channel.sync(i)
        send("Y")

    i = 12
    channel.budget(15)
    marker("H")
    start = record("setup", 512)
    data["calibration"].append(CAL.unpack_from(start))
    at = start[12:].split(b"\0", 1)[0].decode("ascii", "replace")
    data["at"] = dict(
        flow_confirmed=True,
        version_echo="AT+GMR" in at,
        version_response="AT version:" in at,
        lines=[
            line[:140]
            for line in at.splitlines()
            if line.startswith(
                ("AT version:", "SDK version:", "+UART_CUR:", "compile time:", "Bin version:")
            )
        ],
    )
    ack()
    for i in range(12):
        row = spec(i)
        channel.budget(10)
        marker("Q")
        trailer = stamp("Z", token, i)
        send("D", pattern(row, "rx") + (trailer if row["rx"] else b""))
        raw = recv("payload", row["tx"])
        tx = compare(raw, pattern(row, "tx"))
        data["tx_checks"].append(tx)
        if not row["rx"]:
            send("Z")
        marker("R")
        frames, residual, overlap, retries, partial, depth, bad, hl, bc, de = RECORD.unpack(
            record("results", RECORD.size)
        )
        row.update(
            frames=frames,
            residual=residual,
            overlap=overlap,
            retries=retries,
            partial_reads=partial,
            stack=depth,
            unsent=[hl, bc, de],
            tx_check=tx,
            bad_offset=bad,
            valid=False,
        )
        data["windows"].append(row)
        if row["extra"]:
            block = record("telemetry", row["extra"])
            if i in (0, 11):
                data["samples"].extend(intervals(i, block))
            else:
                data["pressure"].extend(pressure(i, block))
        if bad != 0xFFFF:
            if bad >= row["rx"]:
                raise ValueError("impossible RX mismatch offset")
            row["rx_check"] = compare(record("dump", row["rx"]), pattern(row, "rx"))
        row["valid"] = (
            bad == 0xFFFF
            and not tx["mismatches"]
            and not retries
            and 0 < depth < 736
            and 0 < frames <= 500
            and 0 <= overlap <= row["rx"]
            and (i in (0, 11) or overlap > 0)
        )
        ack()
        channel.progress(row)
    i = 13
    channel.budget(12)
    marker("E")
    data["calibration"].append(CAL.unpack(record("final_clock", CAL.size)))
    valid = (
        all(w["valid"] for w in data["windows"])
        and all(r["valid"] for r in data["pressure"])
        and len(data["pressure"]) == 64
        and len(data["samples"]) == 1023
    )
    channel.sync(i)
    send("Y", b"Y" if valid else b"N")
    channel.eof()
    data["complete"] = True
    data["valid"] = valid


def empty(source):
    return dict(
        valid=False,
        complete=False,
        error=None,
        model="divTIESUS Classic",
        source=source,
        windows=[],
        samples=[],
        calibration=[],
        pressure=[],
        tx_checks=[],
    )


class Capture:
    """Single writer keeps socket reads off the disk/fsync path."""

    def __init__(self, conn, folder, source):
        self.conn = conn
        self.folder = folder
        self.start = time.perf_counter_ns()
        self.until = time.monotonic() + 120
        self.offset = {"rx": 0, "tx": 0}
        self.queue = queue.Queue(32768)
        self.failure = None
        self.writer = threading.Thread(target=self.write, daemon=True)
        self.writer.start()
        self.event(-1, "armed", source=source)
        self.sync(-1)

    def write(self):
        try:
            with (
                (self.folder / "pc_rx.bin").open("xb") as rx,
                (self.folder / "pc_tx.bin").open("xb") as tx,
                (self.folder / "eventos.jsonl").open("x", encoding="utf-8") as log,
            ):
                streams = {"rx": rx, "tx": tx}
                while True:
                    entry, buf, done = self.queue.get()
                    if entry is None:
                        return
                    if buf:
                        streams[entry["direction"]].write(buf)
                    if done:
                        for f in streams.values():
                            f.flush()
                            os.fsync(f.fileno())
                    log.write(json.dumps(entry) + "\n")
                    if done:
                        log.flush()
                        os.fsync(log.fileno())
                        done.set()
        except Exception as exc:
            self.failure = exc

    def event(self, i, tag, direction=None, buf=b"", done=None, **extra):
        if self.failure:
            raise OSError("capture writer failed") from self.failure
        row = dict(id=i, tag=tag, ns=time.perf_counter_ns() - self.start, **extra)
        if direction:
            row.update(direction=direction, offset=self.offset[direction], size=len(buf))
            self.offset[direction] += len(buf)
        try:
            self.queue.put_nowait((row, bytes(buf), done))
        except queue.Full as exc:
            raise OSError("capture queue full") from exc

    def sync(self, i):
        done = threading.Event()
        self.event(i, "sync", done=done)
        while not done.wait(0.1):
            if self.failure or time.monotonic() > self.until + 5:
                raise OSError("capture not durable") from self.failure

    def budget(self, seconds):
        self.deadline = min(self.until, time.monotonic() + seconds)

    def timeout(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("window deadline")
        self.conn.settimeout(remaining)

    def receive(self, i, tag, size):
        out = bytearray()
        while len(out) < size:
            self.timeout()
            chunk = self.conn.recv(size - len(out))
            if not chunk:
                raise EOFError(f"{i:02} {tag} {len(out)}/{size}")
            self.event(i, tag, "rx", chunk)
            out.extend(chunk)
        return bytes(out)

    def send(self, i, tag, packet):
        self.event(i, "intent", kind=tag, length=len(packet))
        while packet:
            self.timeout()
            n = self.conn.send(packet)
            if n == 0:
                raise EOFError("socket stopped sending")
            self.event(i, tag, "tx", packet[:n])
            packet = packet[n:]

    def progress(self, row):
        print(
            f"{row['id']:02} {row['variant']:2} {row['frames']} frames, "
            f"residual={row['residual']} RX/TX={row['overlap']} OK={row['valid']}",
            flush=True,
        )

    def eof(self):
        self.timeout()
        extra = self.conn.recv(8192)
        if extra:
            self.event(13, "extra", "rx", extra)
            raise ValueError("bytes after closing record")
        self.event(13, "eof")

    def close(self):
        try:
            self.sync(13)
        finally:
            self.queue.put((None, None, None), timeout=1)
            self.writer.join(3)
            if self.failure or self.writer.is_alive():
                raise OSError("incomplete capture") from self.failure


def collect(conn, folder, manifest, source, channel=None):
    channel = channel or Capture(conn, folder, source)
    channel.conn = conn
    channel.until = time.monotonic() + 120
    channel.event(-1, "accepted", source=source)
    data = empty(source)
    try:
        exchange(channel, manifest, data)
    except Exception as exc:
        data["error"] = f"{type(exc).__name__} {exc}"
        channel.event(-1, "error", reason=data["error"])
    finally:
        channel.close()
    data["clock"] = clock_data(data["calibration"], data["windows"])
    return data


class Archive:
    """Read the real protocol again, including ACKs actually written by the host."""

    def __init__(self, path, evidence):
        self.rx = (path / "pc_rx.bin").read_bytes()
        self.tx = (path / "pc_tx.bin").read_bytes()
        self.inpos = self.outpos = 0
        self.evidence = evidence
        self.source = "unknown"
        self.origin = 0
        self.last = self.eof_ns = None
        self.durable = False
        self.offset = {"rx": 0, "tx": 0}
        self.marks = {}
        self.corrupt = False
        with (path / "eventos.jsonl").open(encoding="utf-8") as events:
            for line in events:
                try:
                    row = json.loads(line)
                except ValueError:
                    self.corrupt = True
                    break
                self.last = row["ns"]
                if row["tag"] == "accepted":
                    self.source = row["source"]
                    self.origin = row["ns"]
                elif row["tag"] == "eof":
                    self.eof_ns = self.last
                elif row["tag"] == "sync" and self.eof_ns is not None:
                    self.durable = True
                if "direction" in row:
                    d = row["direction"]
                    self.corrupt |= row["offset"] != self.offset[d]
                    self.offset[d] += row["size"]
                    self.marks.setdefault(row["id"], {})[row["tag"]] = self.last

    def receive(self, i, tag, size):
        buf = self.rx[self.inpos : self.inpos + size]
        self.inpos += len(buf)
        if tag in ("results", "telemetry", "dump", "setup", "final_clock"):
            (self.evidence / f"{i:02}-{tag}.hex").write_bytes(buf)
        if len(buf) != size:
            raise EOFError(f"{i:02} {tag} {len(buf)}/{size}")
        return buf

    def send(self, i, tag, packet):
        if self.tx[self.outpos : self.outpos + len(packet)] != packet:
            raise ValueError(f"{i:02} {tag} unconfirmed host bytes")
        self.outpos += len(packet)

    def eof(self):
        if (
            self.inpos != len(self.rx)
            or self.outpos != len(self.tx)
            or self.corrupt
            or not self.durable
            or self.offset != {"rx": self.inpos, "tx": self.outpos}
        ):
            raise ValueError("unconfirmed EOF, journal gap or trailing bytes")

    def budget(self, seconds):
        pass

    def sync(self, i):
        pass

    def progress(self, row):
        pass


def hashes(path):
    return {
        f.relative_to(path).as_posix(): digest(f.read_bytes())
        for f in sorted(path.rglob("*"))
        if f.is_file() and "__pycache__" not in f.parts and f.name != "SHA256SUMS"
    }


def seal(path):
    lines = [f"{h}  {name}\n" for name, h in hashes(path).items()]
    with (path / "SHA256SUMS").open("x", encoding="utf-8", newline="\n") as f:
        f.writelines(lines)


def decode(folder, output, raw=None):
    raw = raw or folder
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    data = empty("unknown")
    data["image"] = {key: manifest[key] for key in ("image_sha256", "revision", "utc", "version")}
    evidence = output / "spectrum"
    evidence.mkdir()
    try:
        tape = Archive(raw, evidence)
        data["source"] = tape.source
        data["duration_s"] = (tape.last - tape.origin) / 1e9 if tape.last is not None else None
        exchange(tape, manifest, data)
        data["host_marks_ns"] = tape.marks
        if data["source"] == "hardware":
            data["protocol_duration_s"] = (
                tape.eof_ns
                - tape.origin
                - sum(tape.marks[i]["R"] - tape.marks[i]["D"] for i in range(12))
            ) / 1e9
    except (OSError, EOFError, ValueError, KeyError) as exc:
        data.update(error=f"{type(exc).__name__} {exc}", valid=False, complete=False)
    if (folder / "SHA256SUMS").exists():
        for ln in (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
            sha, name = ln.split("  ", 1)
            item = (folder / name).resolve()
            if (
                not item.is_relative_to(folder.resolve())
                or not item.is_file()
                or digest(item.read_bytes()) != sha
            ):
                data.update(valid=False, error="capture checksum mismatch")
                break
    data["clock"] = clock_data(data["calibration"], data["windows"])
    return data


def analyze(folder, output, raw=None):
    import divmmc_report
    from divmmc_replay import replay

    output.mkdir(parents=True, exist_ok=False)
    data = decode(folder, output, raw)
    if data["complete"] and data["valid"]:
        data["replay"] = replay(folder, data["windows"], data["samples"])
    public = output / "informe"
    public.mkdir()
    result = divmmc_report.render(public, data)
    seal(output)
    print(public / "informe.html", flush=True)
    return result


def serve(folder):
    meta = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if (folder / "eventos.jsonl").exists():
        raise FileExistsError("capture already started")
    if digest((folder / "imagen/DIAG.SNA").read_bytes()) != meta["image_sha256"]:
        raise ValueError("SNA mismatch")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind((meta["bind"], meta["port"]))
        listener.listen(1)
        channel = Capture(None, folder, "hardware")
        print(f"LISTO {meta['bind']}:{meta['port']} | DIAG.SNA", flush=True)
        while True:
            conn, remote = listener.accept()
            if remote[0] == meta["peer"]:
                break
            conn.close()
        with conn:
            print("Conectado", flush=True)
            result = collect(conn, folder, meta, "hardware", channel)
    seal(folder)
    print("PASS" if result["valid"] else f"INCOMPLETA {result['error']}", flush=True)
    return analyze(folder, folder.parent / (folder.name + "-informe"))


def package(folder):
    from importlib.metadata import distribution

    reader = folder / "lector"
    reader.mkdir()
    for name in ("divmmc_diag.py", "divmmc_report.py", "divmmc_replay.py"):
        shutil.copyfile(ROOT / "tools" / name, reader / name)
    # Include the installed emulator (with its licence) for offline replay on this host.
    package = distribution("z80")
    for item in package.files:
        if (
            item.parts[0] == "z80" and item.suffix in (".py", ".pyd", ".so")
        ) or "LICENSE" in item.name:
            target = reader / "z80" / item.name
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(package.locate_file(item), target)
    (reader / "LEEME.txt").write_text(
        f"Python {sys.version.split()[0]} / {sys.platform} / z80 {package.version}\n"
        "Desde la carpeta del experimento, con PowerShell:\n"
        "& 'C:/Program Files/Python311/python.exe' -B lector/divmmc_diag.py analyze . ../nuevo-informe\n",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    prepare_cmd = commands.add_parser("prepare")
    prepare_cmd.add_argument("folder", type=Path)
    prepare_cmd.add_argument("--client-root", type=Path, required=True)
    commands.add_parser("serve").add_argument("folder", type=Path)
    read = commands.add_parser("analyze")
    read.add_argument("folder", type=Path)
    read.add_argument("output", type=Path)
    args = parser.parse_args()
    folder = args.folder.resolve()
    if args.action == "prepare":
        from next_probe import device_ip

        prepare(folder, device_ip(args.client_root, "divtiesus"))
        package(folder)
        print(folder / "imagen/DIAG.SNA")
    elif args.action == "serve":
        if not serve(folder)["valid"]:
            raise SystemExit(1)
    elif not analyze(folder, args.output.resolve())["valid"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
