"""Evaluador de decisiones de C1, M1 y A1: ¿salieron bien las operaciones?

Para cada orden EJECUTADA de los registros (`research/paper/decisiones_<g>.jsonl`) mide, a 1, 5 y 20 sesiones y hasta
hoy, cuánto aportó frente a NO haberla hecho:

    aporte = signo × cantidad × (cierre_h − precio_medio)       signo +1 compra, −1 venta

(una venta que evita una caída aporta; una compra que sube aporta). También frente al mercado (SPY):

    frente_spy = signo × cantidad × precio_medio × (r_valor − r_SPY)   desde el cierre del día de ejecución

Simplificaciones declaradas: sin intereses del efectivo (Alpaca paper no los paga), sin comisiones (paper no cobra; el
deslizamiento ya está en precio_medio), cierres de IEX (feed gratuito) y la referencia del SPY es el cierre del día de
ejecución, no la hora exacta. Las decisiones de NO operar no se evalúan aquí (eso lo hace «¿Aporta el gestor?» del panel
de Competición, cuenta frente a la cartera inicial sin tocar).

Salida: `obsidian/Carteras/Evaluación/evaluacion_decisiones.json` y `AAAA-MM-DD.md`, fuera de git (un árbol sucio
hace abortar INT-11). El supervisor lo recibe en su paquete (clave «evaluacion»). Nunca opera.

    .venv/bin/python -m src.paper.evaluador [--registrar] [--hoy AAAA-MM-DD]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GESTORES = ("C1", "M1", "A1")
HORIZONTES = (1, 5, 20)
REF = "SPY"
DIR_NOTAS = REPO / "obsidian" / "Carteras" / "Evaluación"
SALIDA = DIR_NOTAS / "evaluacion_decisiones.json"   # fuera de git: un árbol sucio hace abortar INT-11


def registro(g: str) -> list[dict]:
    p = REPO / "research" / "paper" / f"decisiones_{g.lower()}.jsonl"
    if not p.exists():
        return []
    out = []
    for l in p.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(l))
        except json.JSONDecodeError:
            continue
    return out


def ejecuciones(g: str, filas: list[dict]) -> list[dict]:
    """Órdenes ejecutadas (total o parcialmente) de acciones/ETF, con fecha de ejecución (día UTC de la hora)."""
    # Una orden que no se llenó el día de la decisión se completa en `seguimiento_previo` de la línea siguiente
    # (p. ej. SHY de M1 del 24-nov): se toma la última versión de cada orden_id y se atribuye a su `fecha_orden`.
    por_id: dict[str, dict] = {}
    for f in filas:
        if f.get("ensayo"):
            continue
        filas_e = [(e, f.get("fecha")) for e in f.get("ejecuciones") or []]
        filas_e += [(e, e.get("fecha_orden") or f.get("fecha")) for e in f.get("seguimiento_previo") or []]
        for e, decision in filas_e:
            q, p = e.get("qty_ejecutada"), e.get("precio_medio")
            if not q or not p or e.get("clase", "accion") != "accion" or e.get("estado") not in ("filled", "partially_filled"):
                continue
            hora = e.get("hora_ejecucion") or ""
            clave = e.get("orden_id") or f"{decision}-{e.get('simbolo')}-{e.get('lado')}"
            por_id[clave] = {"gestor": g, "decision": decision, "fecha_ejec": hora[:10] or decision,
                             "simbolo": e["simbolo"], "lado": e.get("lado"), "qty": float(q), "precio": float(p),
                             "signo": 1 if e.get("lado") == "compra" else -1}
    return list(por_id.values())


def _serie(barras: dict[str, list[dict]], s: str) -> list[tuple[str, float]]:
    return sorted((b["t"][:10], float(b["c"])) for b in barras.get(s) or [] if b.get("c") is not None)


def evaluar_una(x: dict, barras: dict[str, list[dict]]) -> dict:
    ser, ref = _serie(barras, x["simbolo"]), dict(_serie(barras, REF))
    fechas = [d for d, _ in ser]
    out = dict(x)
    if x["fecha_ejec"] not in fechas:
        out["sin_precios"] = True
        return out
    i0 = fechas.index(x["fecha_ejec"])
    nominal = x["qty"] * x["precio"]
    spy0 = ref.get(x["fecha_ejec"])
    marcas = {f"h{h}": i0 + h for h in HORIZONTES}
    marcas["hoy"] = len(ser) - 1
    for k, i in marcas.items():
        if i >= len(ser) or (k != "hoy" and i <= i0) or (k == "hoy" and i <= i0):
            out[k] = None
            continue
        d, c = ser[i]
        aporte = x["signo"] * x["qty"] * (c - x["precio"])
        r_spy = (ref[d] / spy0 - 1) if (spy0 and d in ref) else None
        out[k] = {"fecha": d, "cierre": c, "aporte_usd": round(aporte, 2),
                  "aporte_pct": round(100 * aporte / nominal, 2),
                  "frente_spy_usd": (round(x["signo"] * nominal * ((c / x["precio"] - 1) - r_spy), 2)
                                     if r_spy is not None else None)}
    return out


def resumen(evals: list[dict]) -> dict:
    res = {}
    for g in GESTORES:
        e = [x for x in evals if x["gestor"] == g]
        r = {"ordenes": len(e), "nominal_usd": round(sum(x["qty"] * x["precio"] for x in e), 0)}
        for k in [f"h{h}" for h in HORIZONTES] + ["hoy"]:
            v = [x[k] for x in e if x.get(k)]
            if not v:
                r[k] = None
                continue
            spy = [y["frente_spy_usd"] for y in v if y["frente_spy_usd"] is not None]
            r[k] = {"evaluables": len(v), "aporte_usd": round(sum(y["aporte_usd"] for y in v), 2),
                    "aciertos": round(sum(y["aporte_usd"] > 0 for y in v) / len(v), 2),
                    "frente_spy_usd": round(sum(spy), 2) if spy else None,
                    "baten_spy": round(sum(s > 0 for s in spy) / len(spy), 2) if spy else None}
        res[g] = r
    return res


def calcular(hoy: dt.date, barras_fn=None) -> dict:
    ejs = [x for g in GESTORES for x in ejecuciones(g, registro(g))]
    if not ejs:
        return {"fecha": hoy.isoformat(), "ordenes": [], "resumen": resumen([])}
    simbolos = sorted({x["simbolo"] for x in ejs} | {REF})
    desde = min(dt.date.fromisoformat(x["fecha_ejec"]) for x in ejs) - dt.timedelta(days=3)
    barras = (barras_fn or _barras_alpaca)(simbolos, desde, hoy)
    evals = [evaluar_una(x, barras) for x in ejs]
    return {"version": "evaluador-1", "fecha": hoy.isoformat(),
            "generado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "horizontes_sesiones": list(HORIZONTES), "referencia": REF,
            "resumen": resumen(evals), "ordenes": evals}


def _barras_alpaca(simbolos: list[str], desde: dt.date, hasta: dt.date) -> dict:
    from src.report import panel_competicion as PC
    cl = next(iter(PC.clientes_por_cartera().values()), None)
    if cl is None:
        raise RuntimeError("sin cliente de Alpaca (claves _C1/_M1/_A1)")
    out: dict[str, list[dict]] = {}
    for i in range(0, len(simbolos), 50):
        out.update(cl.barras_diarias(simbolos[i:i + 50], desde, hasta))
    return out


def _fmt(v, suf=" $"):
    return "—" if v is None else f"{v:+,.0f}{suf}".replace(",", ".")


def nota(d: dict) -> str:
    l = [f"# Evaluación de decisiones — {d['fecha']}", "",
         "Cuánto aportó cada orden ejecutada frente a no hacerla (y frente al SPY). Sin intereses ni comisiones.", "",
         "| Cartera | Órdenes | 1 sesión | 5 sesiones | 20 sesiones | Hasta hoy | Aciertos hoy | Frente al SPY hoy |",
         "|---|---|---|---|---|---|---|---|"]
    for g, r in d["resumen"].items():
        c = lambda k: _fmt((r.get(k) or {}).get("aporte_usd"))
        hoy = r.get("hoy") or {}
        l.append(f"| {g} | {r['ordenes']} | {c('h1')} | {c('h5')} | {c('h20')} | {c('hoy')} | "
                 f"{'—' if hoy.get('aciertos') is None else format(hoy['aciertos'], '.0%')} | {_fmt(hoy.get('frente_spy_usd'))} |")
    l += ["", "## Órdenes", "", "| Cartera | Decisión | Valor | Lado | Nominal | Hasta hoy | Frente al SPY |", "|---|---|---|---|---|---|---|"]
    for x in sorted(d["ordenes"], key=lambda x: (x["gestor"], x["decision"] or "")):
        h = x.get("hoy") or {}
        l.append(f"| {x['gestor']} | {x['decision']} | {x['simbolo']} | {x['lado']} | {_fmt(x['qty'] * x['precio'], ' $').lstrip('+')} | "
                 f"{_fmt(h.get('aporte_usd'))} ({h.get('aporte_pct', '—')} %) | {_fmt(h.get('frente_spy_usd'))} |")
    return "\n".join(l) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--registrar", action="store_true")
    ap.add_argument("--hoy")
    a = ap.parse_args(argv)
    hoy = dt.date.fromisoformat(a.hoy) if a.hoy else dt.date.today()
    d = calcular(hoy)
    if a.registrar:
        SALIDA.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        DIR_NOTAS.mkdir(parents=True, exist_ok=True)
        (DIR_NOTAS / f"{hoy.isoformat()}.md").write_text(nota(d), encoding="utf-8")
    print(json.dumps(d["resumen"], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
