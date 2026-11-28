"""Precios unitarios VIGENTES: la única fuente de P.U. para el dashboard, los costos de la IA y Revit.

  P.U. del modelo publicado (contrato, viene de Revit / S10)        ← base, nunca se modifica
      + aprobaciones de precio (versión de precios 1, 2, 3 …)         ← estado/<obra>/precios/<n>.json
      = P.U. vigente  → D.partidas() y D.datos_base()  (todo el sistema lo ve: panel, costos, chat, export)
                      → puente Revit: parametros_revit_<modelo>.json con VZ_Monto_Contractual recalculado

Una cotización de Liz se guarda como «Propuesta, no aprobada» (estado/<obra>/cotizaciones/). Un ingeniero la APRUEBA
aquí: recién entonces cambia el P.U. vigente. Cada aprobación es inmutable, dice quién, cuándo, por qué y de dónde salió,
y encadena el hash de la anterior (igual que las versiones de avance).

Los documentos de valorización ya emitidos en el panel congelan su P.U. (no cambian retroactivamente).
"""
import contextvars
import hashlib
import json
import os
import threading
import time

from nexo_ia import datos as D

_cache = {}                 # (obra, carpeta) -> (firma del índice, vigentes)
_lock = threading.Lock()
_fijado = contextvars.ContextVar("precios_fijados", default=None)   # una versión de avance compartida fija sus precios


def _dir():
    d = D.estado() / "precios"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _canon(o):
    return json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def _hash(v):
    return hashlib.sha256(_canon({k: x for k, x in v.items() if k != "hash"}).encode()).hexdigest()


def _escribir(p, o):
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def indice():
    p = _dir() / "indice.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def leer(n):
    p = _dir() / f"{int(n)}.json"
    if not p.exists():
        raise LookupError(f"No existe la versión de precios {n}")
    return json.loads(p.read_text(encoding="utf-8"))


def base():
    """P.U. del contrato (modelo publicado), sin aprobaciones."""
    return {it: p["pu"] for it, p in D.actual().partidas.items()}


def vigentes():
    """{'n': versión de precios (0 = contrato), 'pu': {item: pu}}. Barato: se llama en cada cálculo de costos."""
    f = _fijado.get()
    if f is not None:
        return f
    p = D.estado() / "precios" / "indice.json"
    firma = p.stat().st_mtime_ns if p.exists() else 0
    k = (D.actual().id, D.actual().version, str(p))
    c = _cache.get(k)
    if c and c[0] == firma:
        return c[1]
    with _lock:
        idx = indice() if firma else []
        v = {"n": 0, "pu": base(), "fecha": None, "autor": None}
        if idx:
            u = leer(idx[-1]["n"])
            v = {"n": u["n"], "pu": {**base(), **u["pu"]}, "fecha": u["fecha"], "autor": u["autor"]}
        _cache[k] = (firma, v)
    return v


class fijar:
    """with fijar(precios): ...  -> los cálculos usan esos precios (lo usa la vista de una versión de avance)."""
    def __init__(self, precios):
        self.p = precios

    def __enter__(self):
        self._t = _fijado.set(self.p)

    def __exit__(self, *a):
        _fijado.reset(self._t)


def aplicar_a_partidas(partidas):
    """Lista/dict de partidas del modelo → copia con el P.U. vigente (y el del contrato en «pu_contrato»)."""
    v = vigentes()
    if not v["n"]:
        return partidas
    def una(p):
        pu = v["pu"].get(p["item"], p["pu"])
        return p if pu == p["pu"] else {**p, "pu": pu, "pu_contrato": p["pu"]}
    return {k: una(p) for k, p in partidas.items()} if isinstance(partidas, dict) else [una(p) for p in partidas]


# ---------------------------------------------------------------- aprobar
def _desde_revision(rid):
    """Cambios de P.U. de una cotización guardada (estado/<obra>/cotizaciones/<id>.json)."""
    if not (isinstance(rid, str) and rid.isalnum() and len(rid) <= 64):
        raise ValueError("Identificador de revisión no válido.")
    p = D.estado() / "cotizaciones" / f"{rid}.json"
    if not p.exists():
        raise LookupError(f"No existe la revisión {rid}")
    r = json.loads(p.read_text(encoding="utf-8"))
    prop = r.get("propuesta") or {}
    cambios = [{"item": c["item"], "pu": float(c["pu_nuevo"])} for c in prop.get("cambios_apu", [])]
    cot = prop.get("cotizacion") or {}
    origen = {"tipo": "cotizacion", "revision": rid, "recurso": cot.get("codigo"), "fuente": cot.get("fuente"),
              "fecha_cotizacion": cot.get("fecha")}
    return cambios, origen


def revisiones():
    """Cotizaciones guardadas (propuestas) y si ya se aprobaron."""
    d = D.estado() / "cotizaciones"
    aprobadas = {(leer(e["n"]).get("origen") or {}).get("revision") for e in indice()}
    out = []
    for p in sorted(d.glob("*.json")) if d.exists() else []:
        r = json.loads(p.read_text(encoding="utf-8"))
        prop = r.get("propuesta") or {}
        cot = prop.get("cotizacion") or {}
        out.append({"id": r["id"], "creada": r.get("creada"), "recurso": (prop.get("recurso") or {}).get("desc") or cot.get("codigo"),
                    "precio": cot.get("precio"), "unidad": cot.get("unidad"), "fuente": cot.get("fuente"),
                    "partidas": [c["item"] for c in prop.get("cambios_apu", [])], "delta_cd": prop.get("delta"),
                    "aprobada": r["id"] in aprobadas})
    return sorted(out, key=lambda x: x["creada"] or "", reverse=True)


def aprobar(autor, nota="", revision=None, cambios=None):
    """Crea la versión de precios N. `revision` = id de una cotización guardada, o `cambios` = [{item, pu}]."""
    if revision:
        cambios, origen = _desde_revision(revision)
    else:
        origen = {"tipo": "manual"}
    P = D.actual().partidas
    limpios = {}
    for c in cambios or []:
        it, pu = str(c.get("item", "")), float(c.get("pu"))
        if it not in P:
            raise ValueError(f"La partida {it} no existe en el presupuesto.")
        if not (pu >= 0) or pu > 1e7:
            raise ValueError(f"P.U. no válido para {it}.")
        limpios[it] = round(pu, 2)
    if not limpios:
        raise ValueError("No hay cambios de precio que aprobar.")
    from nexo_ia import bitacora, costos
    with D.candado("precios"):
        idx = indice()
        ant = vigentes()
        if revision and any((leer(e["n"]).get("origen") or {}).get("revision") == revision for e in idx):
            raise FileExistsError(f"La revisión {revision} ya fue aprobada.")
        detalle = [{"item": it, "desc": P[it]["desc"], "und": P[it]["und"], "pu_antes": ant["pu"].get(it), "pu_nuevo": pu,
                    "pu_contrato": P[it]["pu"], "delta_cd_presupuesto": costos.r2(P[it]["metrado"] * (pu - ant["pu"].get(it, 0)))}
                   for it, pu in sorted(limpios.items()) if abs(pu - ant["pu"].get(it, 0)) > 1e-9]
        if not detalle:
            raise ValueError("Esos precios ya están vigentes.")
        n = (idx[-1]["n"] + 1) if idx else 1
        anterior = leer(idx[-1]["n"]) if idx else None
        v = {"n": n, "fecha": time.strftime("%Y-%m-%dT%H:%M:%S"), "autor": str(autor or "anónimo")[:80], "nota": str(nota or "")[:500],
             "modelo": D.actual().resumen(), "origen": origen, "cambios": detalle,
             "pu": {**(anterior["pu"] if anterior else {}), **{d["item"]: d["pu_nuevo"] for d in detalle}},
             "delta_cd_presupuesto": costos.r2(sum(d["delta_cd_presupuesto"] for d in detalle)),
             "hash_anterior": anterior["hash"] if anterior else None}
        v["hash"] = _hash(v)
        _escribir(_dir() / f"{n}.json", v)
        idx.append({k: v[k] for k in ("n", "fecha", "autor", "nota", "delta_cd_presupuesto", "hash")} | {
            "partidas": [d["item"] for d in detalle], "origen": origen.get("tipo"), "revision": origen.get("revision")})
        _escribir(_dir() / "indice.json", idx)
    bitacora.anotar("aprobar_precios", n=n, autor=v["autor"], nota=v["nota"], origen=origen, partidas=[d["item"] for d in detalle],
                    delta_cd=v["delta_cd_presupuesto"])
    return {"ok": True, **{k: v[k] for k in ("n", "fecha", "autor", "nota", "cambios", "delta_cd_presupuesto", "origen")}}


def verificar_cadena():
    malas, prev = [], None
    for e in indice():
        v = leer(e["n"])
        if _hash(v) != v["hash"] or v["hash"] != e["hash"]:
            malas.append({"n": e["n"], "motivo": "editada a mano"})
        if v.get("hash_anterior") != prev:
            malas.append({"n": e["n"], "motivo": "no encadena con la anterior"})
        prev = v["hash"]
    return {"integra": not malas, "problemas": malas}
