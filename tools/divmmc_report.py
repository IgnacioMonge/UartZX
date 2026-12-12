"""Offline, public-only analysis and standalone Spanish divMMC reports."""

import csv
import html
import json
import math
import statistics
from pathlib import Path


PAIRS = ((1, 2), (3, 4), (5, 6), (7, 8))
ORDER = ("RX", "A", "B", "B", "A", "B", "A", "A", "B", "A", "B", "TX")
PRESSURE_B = (1, 255, 64, 192, 127, 129, 128, 128)
PRESSURE_C = (0, 1, 16, 127, 128, 129, 254, 255)


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def timing(window, clock):
    """Keep fine bounds or explicitly requested reliable frame fallback."""
    t, e = window.get("time_t"), window.get("error_t")
    if clock.get("valid") and number(t) and number(e) and t > e >= 0:
        return t, e, "fino"
    p, frames = clock.get("period_t"), window.get("frames")
    if clock.get("frames_valid") and number(p) and p > 0 and number(frames) and frames > 1:
        return frames * p, p, "cuadros ±1"
    return None, None, "sin cota válida"


def distribution(values):
    values = sorted(values)
    if not values:
        return {"n": 0}
    result = {"n": len(values), "median": statistics.median(values), "max": values[-1]}
    for label, percentile, minimum in (("p95", 0.95, 20), ("p99", 0.99, 100)):
        if len(values) >= minimum:
            result[label] = values[math.ceil(percentile * len(values)) - 1]
    return result


def analyze(data):
    windows, samples = data.get("windows", []), data.get("samples", [])
    clock = data.get("clock", {})
    hz = clock.get("hz", clock.get("cpu_hz", 3500000))
    if not number(hz) or hz <= 0:
        hz = 3500000
    rows = []
    for w in windows:
        t, e, mode = timing(w, clock)
        size = 7680 if w.get("id") in (0, 11) else (4096 if w.get("id") in (9, 10) else 8192)
        overlap, rx = w.get("overlap"), w.get("rx")
        rows.append(
            dict(
                w,
                timed_bytes=size,
                timing_mode=mode,
                bounded_time_t=t,
                bounded_error_t=e,
                seconds=t / hz if t is not None else None,
                error_s=e / hz if e is not None else None,
                speed_kB_s=size * hz / (1000 * t) if t else None,
                overlap_fraction=overlap / rx if number(overlap) and number(rx) and rx else None,
            )
        )
    by_id = {w.get("id"): w for w in rows}
    expected = (
        all(
            i in by_id
            and by_id[i].get("variant") == v
            and by_id[i].get("valid") is True
            and by_id[i].get("rx") == (0 if i == 11 else 4096 if i in (9, 10) else 8192)
            and by_id[i].get("tx") == (0 if i == 0 else 4096 if i in (9, 10) else 8192)
            for i, v in enumerate(ORDER)
        )
        and len(rows) == 12
    )
    pressure = data.get("pressure", [])
    pressure_checks = []
    for p in pressure:
        valid = p.get("valid") is True and not p.get("tx_failed")
        call = p.get("call")
        schedule_ok = isinstance(call, int) and 1 <= call <= 32
        if schedule_ok:
            group, slot = divmod(call - 1, 8)
            schedule_ok = (
                p.get("group") == group + 1
                and p.get("b") == PRESSURE_B[slot]
                and p.get("c") == PRESSURE_C[(slot + 2 * group) % 8]
            )
        valid = valid and schedule_ok
        for done, capacity in (("tx", "b"), ("rx", "c")):
            valid = (
                valid
                and number(p.get(done))
                and number(p.get(capacity))
                and 0 <= p[done] <= p[capacity]
            )
        if p.get("c") == 0:
            valid = valid and p.get("rx") == 0 and p.get("zero_capacity_ok") is True
        pressure_checks.append(dict(p, analysis_valid=bool(valid)))
    pressure_complete = len(pressure) == 64 and all(
        sorted(p.get("call", -1) for p in pressure if p.get("id") == i) == list(range(1, 33))
        for i in (9, 10)
    )
    pressure_ok = pressure_complete and all(p["analysis_valid"] for p in pressure_checks)
    pressure_summary = []
    for i in (9, 10):
        calls = [p for p in pressure if p.get("id") == i]
        total_rx = (
            sum(p["rx"] for p in calls)
            if calls and all(number(p.get("rx")) for p in calls)
            else None
        )
        pressure_summary.append(
            {
                "id": i,
                "calls": len(calls),
                "rx_during_calls": total_rx,
                "pending_before_drain": 4096 - total_rx if total_rx is not None else None,
            }
        )
    integral = (
        data.get("valid") is True
        and data.get("complete") is True
        and expected
        and not data.get("error")
    )
    pairs = []
    for first, last in PAIRS:
        pair = {
            "ids": [first, last],
            "order": "".join(by_id[i].get("variant", "?") for i in (first, last) if i in by_id),
            "clean": False,
            "gain_lower_kB_s": None,
            "gain_upper_kB_s": None,
        }
        members = [by_id.get(first), by_id.get(last)]
        if all(members) and {w.get("variant") for w in members} == {"A", "B"}:
            a = next(w for w in members if w["variant"] == "A")
            b = next(w for w in members if w["variant"] == "B")
            clean = all(
                w.get("valid") is True
                and w.get("rx") == 8192
                and w.get("tx") == 8192
                and w.get("retries", 0) == 0
                and w["seconds"] is not None
                for w in members
            )
            pair["clean"] = clean
            if clean:
                ta, tb, ea, eb = a["seconds"], b["seconds"], a["error_s"], b["error_s"]
                pair.update(
                    time_saved_s=ta - tb,
                    time_saved_percent=100 * (ta - tb) / ta,
                    gain_kB_s=8.192 / tb - 8.192 / ta,
                    gain_lower_kB_s=8.192 / (tb + eb) - 8.192 / (ta - ea),
                    gain_upper_kB_s=8.192 / (tb - eb) - 8.192 / (ta + ea),
                    throughput_gain_percent=100 * (ta / tb - 1),
                )
        pairs.append(pair)
    lower = [p["gain_lower_kB_s"] for p in pairs if p["clean"]]
    hardware = data.get("source") == "hardware"
    without_threshold = (
        integral and pressure_ok and hardware and len(lower) == 4 and all(g > 0 for g in lower)
    )
    median_lower = statistics.median(lower) if len(lower) == 4 else None
    recommend = without_threshold and median_lower >= 1
    reasons = []
    if not hardware:
        reasons.append(
            "Solo los datos de una sesión física permiten recomendar un cambio de rutina."
        )
    if not integral:
        reasons.append("La captura incompleta o inválida impide calcular la ganancia global.")
    if not pressure_ok:
        reasons.append("La comprobación de presión ha fallado o quedó incompleta.")
    if len(lower) != 4:
        reasons.append("Faltan cuatro parejas limpias con cotas de tiempo válidas.")
    elif any(g <= 0 for g in lower):
        reasons.append("La incertidumbre cubre la mejora o existe regresión en alguna pareja.")
    elif median_lower < 1:
        reasons.append("La mediana de la ganancia mínima no alcanza 1 kB/s por sentido.")
    if recommend:
        reasons.append(
            "B supera el margen de error en ambos órdenes y alcanza el umbral de 1 kB/s sin fallos de presión."
        )
    summaries = []
    for direction in ("rx", "tx"):
        for group in ("sin IRQ", "con IRQ", "censuradas sin IRQ", "censuradas con IRQ"):
            selected = [
                s
                for s in samples
                if s.get("direction") == direction
                and (
                    ("censuradas " if s.get("censored") else "")
                    + ("con IRQ" if s.get("irq") else "sin IRQ")
                )
                == group
            ]
            summaries.append(
                {
                    "direction": direction,
                    "group": group,
                    "n": len(selected),
                    "lower_t": distribution([s["lo_t"] for s in selected if number(s.get("lo_t"))]),
                    "upper_t": distribution([s["hi_t"] for s in selected if number(s.get("hi_t"))]),
                    "open_upper": sum(s.get("hi_t") is None for s in selected),
                }
            )
    useful = (
        sum(w["seconds"] for w in rows)
        if len(rows) == 12 and all(w["seconds"] is not None for w in rows)
        else None
    )
    duration = data.get("duration_s")
    outside = (
        duration - useful
        if number(duration) and useful is not None and duration >= useful
        else None
    )
    protocol = data.get("protocol_duration_s")
    if not number(protocol) or protocol < 0:
        protocol = None
    return {
        "integrity": "ÍNTEGRO"
        if integral
        else "INCOMPLETO"
        if not data.get("complete")
        else "FALLO",
        "clock": "FINO VÁLIDO" if clock.get("valid") else "SIN PRECISIÓN FINA",
        "hz": hz,
        "seconds_nominal": not clock.get("frequency_calibrated", False),
        "pressure_ok": pressure_ok,
        "pressure": pressure_checks,
        "pressure_summary": pressure_summary,
        "windows": rows,
        "pairs": pairs,
        "sample_statistics": summaries,
        "useful_duration_s": useful,
        "protocol_duration_s": protocol,
        "outside_timed_duration_s": outside,
        "total_duration_s": duration,
        "decision": {
            "recommendation": "B" if recommend else "A",
            "without_threshold": bool(without_threshold),
            "median_lower_kB_s": median_lower if integral else None,
            "reasons": reasons,
        },
    }


def cell(value):
    if value is None:
        return "—"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True)
    if isinstance(value, bool):
        return "Sí" if value else "No"
    return html.escape(str(value))


def table(rows, columns):
    return (
        '<div class="scroll"><table><thead><tr>'
        + "".join(f"<th>{cell(label)}</th>" for _, label in columns)
        + "</tr></thead><tbody>"
        + "".join(
            "<tr>" + "".join(f"<td>{cell(row.get(key))}</td>" for key, _ in columns) + "</tr>"
            for row in rows
        )
        + "</tbody></table></div>"
    )


def csv_write(path, rows, preferred=()):
    fields = list(dict.fromkeys([*preferred, *(key for row in rows for key in row)]))
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(
            {
                k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
                for k, v in row.items()
            }
            for row in rows
        )


def time_chart(rows):
    valid = [w for w in rows if w.get("bounded_time_t") is not None]
    if not valid:
        return "<p>No hay tiempos con cota válida.</p>"
    maximum = max(w["bounded_time_t"] + w["bounded_error_t"] for w in valid)
    parts = [
        f'<svg viewBox="0 0 900 {len(valid) * 34 + 35}" role="img" aria-label="Tiempos por ventana en ciclos T; segmentos negros: incertidumbre">'
    ]
    for n, w in enumerate(valid):
        y = n * 34 + 12
        t, e = w["bounded_time_t"], w["bounded_error_t"]
        x, lo, hi = (100 + 630 * v / maximum for v in (t, t - e, t + e))
        color = "#126b87" if w.get("variant") == "B" else "#cf7d26"
        parts.append(
            f'<text x="5" y="{y + 15}">{cell(w.get("id"))} · {cell(w.get("variant"))}</text><rect x="100" y="{y}" width="{x - 100}" height="20" fill="{color}"/><path d="M {lo} {y + 10} H {hi} M {lo} {y + 4} V {y + 16} M {hi} {y + 4} V {y + 16}" stroke="#152536"/><text x="{hi + 8}" y="{y + 15}">{cell(t)} T</text>'
        )
    return "".join(parts) + "</svg>"


def wait_chart(samples):
    shown = [s for s in samples if number(s.get("lo_t"))]
    if not shown:
        return "<p>No hay intervalos de sondeo observados.</p>"
    parts = [
        "<p>Cada segmento vertical representa un intervalo en orden de captura. "
        "La línea discontinua marca los 304 T del modelo. Las flechas indican cotas abiertas.</p>"
    ]
    for direction in ("rx", "tx"):
        rows = [s for s in shown if s.get("direction") == direction]
        if not rows:
            continue
        top = max(350, max(s.get("hi_t") or s["lo_t"] for s in rows))
        scale = 165 / top
        title = f"{direction.upper()} · {len(rows)} intervalos"
        parts.append(
            f'<svg viewBox="0 0 920 240" role="img" aria-label="{title}">'
            f'<text x="62" y="18">{title}</text>'
        )
        for t in (0, 304, top):
            y = 202 - t * scale
            parts.append(
                f'<text x="0" y="{y + 4:.2f}">{t} T</text>'
                f'<path d="M62 {y:.2f}H900" stroke="#718496" stroke-dasharray="4 4"/>'
            )
        for i, s in enumerate(rows):
            x = 62 + 838 * i / max(len(rows) - 1, 1)
            lo, hi = s["lo_t"], s.get("hi_t")
            y = 202 - (hi if hi is not None else top) * scale
            color = "#a12727" if s.get("censored") else "#cf7d26" if s.get("irq") else "#126b87"
            arrow = "m-3 3l3 -3 3 3" if hi is None else ""
            parts.append(
                f'<path d="M{x:.2f} {202 - lo * scale:.2f}V{y:.2f}{arrow}" fill="none" '
                f'stroke="{color}" stroke-width="1.5"><title>#{i} · {lo}–{hi or "?"} T</title></path>'
            )
            if i % 64 == 0:
                parts.append(f'<text x="{x:.2f}" y="222">{i}</text>')
        parts.append("</svg>")
    return "".join(parts)


def render(output: Path, data: dict):
    """Write derived files to an existing fresh directory; never include private inputs."""
    output = Path(output)
    analysis = analyze(data)
    result = dict(data, analysis=analysis)
    (output / "resultado.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    csv_write(output / "ventanas.csv", analysis["windows"], ("id", "variant"))
    csv_write(
        output / "esperas.csv",
        data.get("samples", []),
        ("direction", "index", "lo_t", "hi_t", "irq", "censored"),
    )
    csv_write(output / "presion.csv", analysis["pressure"], ("id", "group", "call", "b", "c"))
    decision = analysis["decision"]
    window_columns = [
        (k, label)
        for k, label in (
            ("id", "ID"),
            ("variant", "Variante"),
            ("rx", "RX B"),
            ("tx", "TX B"),
            ("timed_bytes", "B cronometrados"),
            ("frames", "Cuadros"),
            ("residual", "Residual"),
            ("time_t", "T bruto"),
            ("error_t", "Cota T"),
            ("timing_mode", "Reloj"),
            ("seconds", "s"),
            ("speed_kB_s", "kB/s por sentido"),
            ("overlap_fraction", "Solapamiento RX"),
            ("overlap", "RX durante TX B"),
            ("retries", "Reintentos"),
            ("partial_reads", "Parciales"),
            ("stack", "Pila B"),
            ("valid", "Válida"),
        )
    ]
    body = f'<header><p class="eyebrow">UARTZX · DIVMMC · DIAGNÓSTICO UART</p><h1>Rendimiento dúplex de la UART</h1><p>{cell(data.get("model", "divTIESUS Classic"))} · {cell(data.get("source", "desconocido"))}</p></header><main><div class="cards"><article><small>Integridad</small><strong>{analysis["integrity"]}</strong></article><article><small>Reloj</small><strong>{analysis["clock"]}</strong></article><article><small>Recomendación</small><strong>Conservar A</strong></article></div>'
    if decision["recommendation"] == "B":
        body = body.replace("<strong>Conservar A</strong>", "<strong>Adoptar B</strong>")
    body += (
        "<section><h2>Decisión</h2><ul>"
        + "".join(f"<li>{cell(reason)}</li>" for reason in decision["reasons"])
        + "</ul>"
    )
    sizes = data.get("replay", {}).get("routine_bytes")
    if sizes:
        body += f"<p>A ocupa {int(sizes['A'])} B y B ocupa {int(sizes['B'])} B.</p>"
    body += "<p>Exigimos una mejora de al menos 1 kB/s por sentido.</p>"
    if decision["median_lower_kB_s"] is not None:
        body += f"<p>La mediana de la ganancia mínima es {decision['median_lower_kB_s']:.4f} kB/s por sentido.</p>"
        if data.get("source") == "hardware" and analysis["pressure_ok"]:
            threshold = "supera" if decision["without_threshold"] else "no supera"
            body += f"<p>Sin aplicar el umbral de utilidad, B {threshold} el margen de error en las cuatro parejas.</p>"
    if data.get("error"):
        body += f'<p class="error">Primer error · {cell(data["error"])}</p>'
    body += "</section><section><h2>Duración y alcance</h2>" + table(
        [
            {
                "useful": analysis["useful_duration_s"],
                "protocol": analysis["protocol_duration_s"],
                "outside": analysis["outside_timed_duration_s"],
                "total": analysis["total_duration_s"],
            }
        ],
        [
            ("useful", "Útil cronometrada s"),
            ("protocol", "Protocolo medido s"),
            ("outside", "Fuera de tramos cronometrados s"),
            ("total", "Total s"),
        ],
    )
    body += (
        f"<p>El Spectrum mide cada sentido por separado. La conversión a segundos usa "
        f"{cell(analysis['hz'])} Hz {'nominales' if analysis['seconds_nominal'] else 'calibrados'}. "
        "Las ventanas 00 y 11 cronometran 7680 B cada una. Los 512 B de sondeo quedan fuera. "
        "El PC mide desde la aceptación de TCP hasta la escritura final del diario. "
        "La columna de protocolo excluye los intervalos entre la entrega de datos al sistema "
        "y la recepción de cada cabecera de resultados.</p></section>"
    )
    evidence = []
    for w in analysis["windows"]:
        tx = w.get("tx_check", {})
        bad = w.get("bad_offset")
        evidence.append(
            dict(
                id=w["id"],
                rx=w["rx"],
                tx=tx.get("n"),
                first_rx=None if bad == 65535 else bad,
                tx_errors=tx.get("mismatches"),
                first_tx=tx.get("first"),
                stack=w.get("stack"),
                valid=w.get("valid"),
            )
        )
    body += (
        "<section><h2>Integridad de los datos</h2>"
        "<p>El Spectrum compara RX en memoria y el PC comprueba TX byte a byte. "
        "Los desplazamientos empiezan en cero. Cada registro incluye un CRC de 16 bits.</p>"
        + table(
            evidence,
            [
                ("id", "ID"),
                ("rx", "RX previstos, B"),
                ("tx", "TX recibidos, B"),
                ("first_rx", "Primer error RX"),
                ("tx_errors", "Errores TX"),
                ("first_tx", "Primer error TX"),
                ("stack", "Pila máxima, B"),
                ("valid", "Válida"),
            ],
        )
    )
    if data.get("at", {}).get("flow_confirmed"):
        body += "<p>La ESP aceptó 115200 baudios, 8N1 y CTS.</p>"
        for line in data["at"].get("lines", []):
            body += f"<code>{cell(line)}</code><br>"
    body += "</section>"
    body += (
        "<section><h2>Tiempos por ventana</h2><p>A usa la rutina estándar. B usa la alternativa incluida en la imagen. Cada barra indica el tiempo medido y la línea negra, su incertidumbre.</p>"
        + time_chart(analysis["windows"])
        + "<details><summary>Datos completos de las ventanas, sin redondear</summary>"
        + table(analysis["windows"], window_columns)
        + "</details></section>"
    )
    body += (
        "<section><h2>Cuatro parejas · orden compensado</h2><p>g mín. = 8,192/(tB+EB) − 8,192/(tA−EA). Solo las ventanas limpias con cotas positivas participan. Una sesión parcial conserva comparaciones locales para diagnóstico, sin ganancia global.</p>"
        + table(
            analysis["pairs"],
            [
                ("ids", "IDs"),
                ("order", "Orden"),
                ("clean", "Limpia"),
                ("time_saved_s", "Ahorro s"),
                ("time_saved_percent", "Ahorro %"),
                ("gain_kB_s", "Ganancia kB/s"),
                ("gain_lower_kB_s", "Mínima kB/s"),
                ("gain_upper_kB_s", "Máxima kB/s"),
                ("throughput_gain_percent", "Caudal + %"),
            ],
        )
        + "</section>"
    )
    body += (
        "<section><h2>Intervalos de espera</h2><p>Las cotas inferiores y superiores se resumen por separado en ciclos T. La tabla incluye mediana y máximo desde una observación, p95 desde 20 y p99 desde 100, por rango más próximo. El azul identifica las muestras limpias, el ámbar las afectadas por interrupciones y el rojo las que agotaron el límite de sondeo.</p>"
        + wait_chart(data.get("samples", []))
        + table(
            analysis["sample_statistics"],
            [
                ("direction", "Sentido"),
                ("group", "Grupo"),
                ("n", "n"),
                ("lower_t", "Cotas inferiores T"),
                ("upper_t", "Cotas superiores T"),
                ("open_upper", "Sin cota superior"),
            ],
        )
        + "<details><summary>Muestras originales · estados y sondeos</summary>"
        + table(
            data.get("samples", []),
            [
                ("direction", "Sentido"),
                ("index", "Índice"),
                ("lo_t", "Desde T"),
                ("hi_t", "Hasta T"),
                ("irq", "IRQ"),
                ("censored", "Censurada"),
                ("first", "Estado inicial"),
                ("last", "Estado final"),
                ("polls", "Sondeos"),
            ],
        )
        + "</details></section>"
    )
    body += (
        f"<section><h2>Presión controlada</h2><p>Resultado · {'ÍNTEGRA' if analysis['pressure_ok'] else 'INCOMPLETA O CON FALLO'}. Se requieren 32 llamadas por ventana y ningún consumo con C=0. Cada ventana ofrece 3640 plazas para 4096 B. Quedan al menos 456 B pendientes hasta el drenaje. La comparación de RX comprueba la entrega final.</p>"
        + table(
            analysis["pressure_summary"],
            [
                ("id", "ID"),
                ("calls", "Llamadas"),
                ("rx_during_calls", "RX en llamadas B"),
                ("pending_before_drain", "Pendiente antes del drenaje B"),
            ],
        )
        + "<details><summary>Registros de presión</summary>"
        + table(
            analysis["pressure"],
            [
                ("id", "ID"),
                ("group", "Grupo"),
                ("call", "Llamada"),
                ("b", "B"),
                ("c", "C"),
                ("tx", "TX B"),
                ("rx", "RX B"),
                ("cf", "CF"),
                ("tx_failed", "Latch TX"),
                ("zero_capacity_ok", "C=0 correcto"),
                ("pre_status", "Estado antes"),
                ("post_status", "Estado después"),
                ("analysis_valid", "Válida"),
            ],
        )
        + "</details></section>"
    )
    replay = data.get("replay", {})
    body += f"<section><h2>Modelo y reproducción archivada</h2><p>Estado · {cell(replay.get('status', 'no disponible'))}. El modelo asigna 304 T a TX ocupado y otros 304 T al siguiente RX. Cada intervalo resume los extremos ensayados de fase y servicio. Las columnas de error y contadores corresponden a la primera combinación. El intervalo refleja sensibilidad a estos supuestos.</p>"
    summary = replay.get("sample_summary", {})
    if summary:
        body += (
            "<p>Si el retardo fuera constante, tendría que pertenecer a la intersección "
            "de todos los intervalos sin IRQ ni censura. El último sondeo negativo queda "
            "fuera del intervalo. Una intersección vacía descarta un retardo fijo.</p>"
        )
        body += table(
            [dict(direction=d.upper(), **s) for d, s in summary.items()],
            [
                ("direction", "Sentido"),
                ("used", "Muestras válidas"),
                ("exclude_baseline", "Excluyen 304 T"),
                ("fixed_service_t", "Retardo fijo compatible, T"),
            ],
        )
    replay_rows = [
        dict(id=w.get("id"), variant=w.get("variant"), scenario=name, **scenario)
        for w in replay.get("windows", [])
        for name, scenario in w.get("scenarios", {}).items()
        if isinstance(scenario, dict) and w.get("id") in range(1, 11)
    ]
    body += "<details><summary>Predicciones y contadores por ventana</summary>"
    body += table(
        replay_rows,
        [
            ("id", "ID"),
            ("variant", "Variante"),
            ("scenario", "Escenario"),
            ("elapsed_t", "Tiempo estimado T"),
            ("elapsed_t_bounds", "Intervalo T"),
            ("error_t", "Error T"),
            ("overlap_bounds", "Solapamiento estimado, B"),
            ("error_overlap", "Error RX B"),
            ("counters", "Contadores estimados"),
            ("error", "Incidencia"),
        ],
    )
    body += "</details><p>Para atribuir una causa hay que mejorar la predicción de ambos bucles en los dos órdenes y explicar el comportamiento bajo presión. La UART puede liberar TX antes de terminar el bit de parada.</p></section>"
    body += (
        '<section><h2>Límites y evidencia</h2><p>Los relojes del PC y del Spectrum son independientes. El registro #C7 refleja el estado de la UART en cada lectura. Separar el efecto del control de flujo, la ESP y la red Wi-Fi requiere una captura de las señales eléctricas.</p><p><a href="resultado.json">Resultado y evidencia pública</a> · <a href="ventanas.csv">Ventanas CSV</a> · <a href="esperas.csv">Esperas CSV</a> · <a href="presion.csv">Presión CSV</a></p><details><summary>Calibración conservada</summary><pre>'
        + cell(json.dumps(data.get("clock", {}), ensure_ascii=False, indent=2))
        + "</pre></details><details><summary>Identificación de la imagen</summary><pre>"
        + cell(json.dumps(data.get("image", {}), ensure_ascii=False, indent=2))
        + "</pre></details></section></main><footer>Informe local · sin dependencias externas · originales conservados por el colector</footer>"
    )
    css = "body{margin:0;background:#f3f5f7;color:#152536;font:16px/1.6 system-ui,sans-serif}header,main,footer{max-width:1180px;margin:auto;padding:28px}header{padding-top:48px}h1{font-size:clamp(2rem,4vw,3rem);line-height:1.15;margin:12px 0}h2{font-size:1.25rem}p{max-width:95ch}.eyebrow,small{font-size:.75rem;letter-spacing:.1em;color:#526577}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px}article,section{background:white;border:1px solid #dce3e9;border-radius:12px;padding:22px;margin-bottom:20px}strong,small{display:block}strong{font-size:1.3rem}table{border-collapse:collapse;min-width:100%;font-size:.82rem;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:10px;border-bottom:1px solid #dce3e9;white-space:nowrap}th{background:#edf2f5}td{max-width:50ch;white-space:normal;overflow-wrap:anywhere}.scroll{overflow:auto}summary{cursor:pointer;font-weight:600;padding:12px 0}svg{width:100%;height:auto}svg text{font:13px system-ui}a{color:#126b87}.error{color:#a12727}pre{white-space:pre-wrap;overflow-wrap:anywhere}footer{font-size:.8rem;color:#526577}@media print{body{background:white}header,main{padding:10px}section{break-inside:avoid}details{display:block}.scroll{overflow:visible}}"
    (output / "informe.html").write_text(
        '<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:"><title>UartZX · diagnóstico divMMC</title><style>'
        + css
        + "</style>"
        + body
        + "</html>",
        encoding="utf-8",
    )
    return result
