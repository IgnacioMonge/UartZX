"""Prepare and collect one Classic divTIESUS hardware A/B run."""

import argparse
import hashlib
import ipaddress
import json
import secrets
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path

from next_probe import ROOT, device_ip, receive_exact


SIZE = 8192
PORT = 6146
REPORT = struct.Struct("<ccHHH")


def payload(direction):
    return hashlib.shake_256(b"UartZX/divTIESUS/AB/1/" + direction).digest(SIZE)


def hello(token):
    return f"UARTAB/1 {token}\n".encode("ascii")


def prepare(folder, peer, bind, port, *, shared=False):
    peer = str(ipaddress.IPv4Address(peer))
    if not 1 <= port <= 65535:
        raise ValueError("invalid TCP port")
    if folder.exists():
        raise FileExistsError(folder)
    if bind is None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
            route.connect((peer, port))
            bind = route.getsockname()[0]
    bind = str(ipaddress.IPv4Address(bind))
    token = secrets.token_hex(8)
    with tempfile.TemporaryDirectory() as temp:
        build = Path(temp)
        (build / "ab_config.inc").write_text(
            f'connect: db \'AT+CIPSTART="TCP","{bind}",{port}\',13,10,0\n'
            f'hello: db "UARTAB/1 {token}",10,0\n',
            encoding="ascii",
        )
        for direction in (b"tx", b"rx"):
            (build / f"ab_{direction.decode()}.bin").write_bytes(payload(direction))
        subprocess.run(
            [
                "sjasmplus",
                "--nologo",
                "--msg=war",
                *(["-DAB_SHARED=1"] if shared else []),
                f"-I{build.as_posix()}",
                (ROOT / "examples/divmmc_ab.asm").as_posix(),
            ],
            cwd=build,
            check=True,
        )
        image = (build / "UARTAB.SNA").read_bytes()
    if len(image) != 27 + 49152:
        raise ValueError("expected a 48K SNA")
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "UARTAB.SNA").write_bytes(image)
    manifest = dict(
        comparison="standard-vs-shared" if shared else "separate-vs-interleaved",
        peer=peer,
        bind=bind,
        port=port,
        token=token,
        image_sha256=hashlib.sha256(image).hexdigest(),
    )
    (folder / "run.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(folder / "UARTAB.SNA", flush=True)


def exchange(conn, token, result):
    """Same payload both legs. Every boundary is strict, including the final EOF."""
    deadline = time.monotonic() + 120

    def read(n):
        return receive_exact(conn, n, deadline)

    if read(len(hello(token))) != hello(token):
        raise ValueError("snapshot/run token mismatch")
    conn.sendall(b"!UX1\n")
    sending, expected = payload(b"rx"), payload(b"tx")
    for phase in (b"A", b"B"):
        if read(1) != phase:
            raise ValueError("unexpected phase or extra data")
        conn.sendall(sending + b"\xf1" + phase + b"\x6b\xa5")
        actual = read(SIZE)
        first_tx = next(
            (i for i, (x, y) in enumerate(zip(actual, expected)) if x != y), None
        )
        magic, tag, frames, overlap, first_rx = REPORT.unpack(read(REPORT.size))
        row = dict(
            phase=phase.decode(),
            frames=frames,
            rx_during_tx=overlap,
            tx_first_mismatch=first_tx,
            rx_check=first_rx,
        )
        result["phases"].append(row)
        if magic != b"R" or tag != phase:
            raise ValueError(f"{phase!r}: damaged TX boundary or report")
        if first_tx is not None or first_rx != 0xFFFF:
            raise ValueError(f"{phase!r}: data or RX boundary mismatch: {row}")
        duplex = phase == b"B" or result.get("comparison") == "standard-vs-shared"
        valid_overlap = 0 < overlap <= SIZE if duplex else overlap == 0
        if not (0 < frames < 1500 and valid_overlap):
            raise ValueError(f"{phase!r}: invalid timing or RX/TX overlap: {row}")
        print(
            f"{phase.decode()}: {frames} frames, RX durante TX {overlap}, "
            f"{SIZE} B exactos por sentido",
            flush=True,
        )
        conn.sendall(b"Y")
    conn.settimeout(12)
    if conn.recv(1):
        raise ValueError("extra TX byte after final report")
    a, b = [row["frames"] for row in result["phases"]]
    result["time_reduction_percent"] = round(100 * (a - b) / a, 2)


def serve(folder):
    manifest = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    if (
        hashlib.sha256((folder / "UARTAB.SNA").read_bytes()).hexdigest()
        != manifest["image_sha256"]
    ):
        raise ValueError("snapshot and manifest differ")
    output = folder / "resultado.json"
    if output.exists():
        raise FileExistsError(f"this run already has a result: {output}")
    result = dict(
        comparison=manifest.get("comparison", "separate-vs-interleaved"),
        valid=False,
        phases=[],
        bytes_per_direction_per_phase=SIZE,
        token=manifest["token"],
        image_sha256=manifest["image_sha256"],
    )
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind((manifest["bind"], manifest["port"]))
        listener.listen(1)
        print(
            f"LISTO {manifest['bind']}:{manifest['port']} | abre UARTAB.SNA una vez",
            flush=True,
        )
        while True:
            conn, remote = listener.accept()
            if remote[0] == manifest["peer"]:
                break
            conn.close()
        with conn:
            try:
                exchange(conn, manifest["token"], result)
                result["valid"] = True
            except (OSError, EOFError, ValueError) as error:
                result["error"] = str(error)
                try:
                    conn.sendall(b"N")
                except OSError:
                    pass
    with output.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
    if not result["valid"]:
        raise ValueError(f"PRUEBA NO VALIDA: {result['error']}")
    print(
        f"PASS. Reduccion de tiempo: {result['time_reduction_percent']}%. {output}",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    build = commands.add_parser("prepare")
    build.add_argument("folder", type=Path)
    build.add_argument(
        "--peer", help="Spectrum IPv4, otherwise use the named BridgeZX entry"
    )
    build.add_argument("--device", default="divtiesus")
    build.add_argument("--client-root", type=Path)
    build.add_argument(
        "--bind", help="PC LAN IPv4, normally selected from the route to the Spectrum"
    )
    build.add_argument("--port", type=int, default=PORT)
    build.add_argument(
        "--shared", action="store_true", help="compare standard and shared duplex"
    )
    commands.add_parser("serve").add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        if not args.peer and not args.client_root:
            parser.error("prepare needs --client-root or --peer")
        prepare(
            args.folder.resolve(),
            args.peer or device_ip(args.client_root, args.device),
            args.bind,
            args.port,
            shared=args.shared,
        )
    else:
        serve(args.folder.resolve())
