import datetime as dt

from src.paper import evaluador as EV


def _b(pares):
    return [{"t": f"{d}T05:00:00Z", "c": c} for d, c in pares]


BARRAS = {
    "AAA": _b([("2026-12-01", 100), ("2026-12-02", 110), ("2026-12-03", 105)]),
    "SPY": _b([("2026-12-01", 500), ("2026-12-02", 505), ("2026-12-03", 510)]),
}


def _orden(lado, decision="2026-12-01", estado="filled"):
    return {"simbolo": "AAA", "clase": "accion", "lado": lado, "estado": estado, "qty_ejecutada": 10,
            "precio_medio": 100.0, "hora_ejecucion": f"{decision}T15:00:00Z", "orden_id": f"id-{lado}"}


def test_compra_que_sube_aporta_y_venta_que_sube_resta():
    c = EV.evaluar_una(EV.ejecuciones("A1", [{"fecha": "2026-12-01", "ejecuciones": [_orden("compra")]}])[0], BARRAS)
    v = EV.evaluar_una(EV.ejecuciones("A1", [{"fecha": "2026-12-01", "ejecuciones": [_orden("venta")]}])[0], BARRAS)
    assert c["h1"]["aporte_usd"] == 100.0 and v["h1"]["aporte_usd"] == -100.0
    assert c["hoy"]["aporte_usd"] == 50.0 and c["hoy"]["fecha"] == "2026-12-03"
    # frente al SPY: 10 × 100 × (5 % − 2 %) = 30
    assert c["hoy"]["frente_spy_usd"] == 30.0 and v["hoy"]["frente_spy_usd"] == -30.0
    assert c["h5"] is None and c["h20"] is None


def test_orden_llenada_despues_se_toma_de_seguimiento_previo_sin_duplicar():
    filas = [{"fecha": "2026-12-01", "ejecuciones": [_orden("compra", estado="new")]},
             {"fecha": "2026-12-02", "ejecuciones": [],
              "seguimiento_previo": [{**_orden("compra"), "fecha_orden": "2026-12-01"}]}]
    e = EV.ejecuciones("M1", filas)
    assert len(e) == 1 and e[0]["decision"] == "2026-12-01"


def test_ensayos_y_no_ejecutadas_fuera_y_sin_precios_marcado():
    filas = [{"fecha": "2026-12-01", "ensayo": True, "ejecuciones": [_orden("compra")]},
             {"fecha": "2026-12-01", "ejecuciones": [_orden("compra", estado="canceled")]}]
    assert EV.ejecuciones("C1", filas) == []
    x = EV.ejecuciones("C1", [{"fecha": "2026-12-09", "ejecuciones": [_orden("compra", decision="2026-12-09")]}])[0]
    assert EV.evaluar_una(x, BARRAS)["sin_precios"]


def test_resumen_y_nota(monkeypatch):
    monkeypatch.setattr(EV, "registro", lambda g: [{"fecha": "2026-12-01", "ejecuciones": [_orden("compra")]}] if g == "C1" else [])
    d = EV.calcular(dt.date(2026, 12, 3), barras_fn=lambda s, a, b: BARRAS)
    r = d["resumen"]["C1"]
    assert r["ordenes"] == 1 and r["hoy"]["aporte_usd"] == 50.0 and r["hoy"]["aciertos"] == 1.0
    assert d["resumen"]["M1"]["ordenes"] == 0
    assert "| C1 | 1 | +100 $ |" in EV.nota(d)
