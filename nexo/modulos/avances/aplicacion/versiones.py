"""Versiones de avance: el control de versiones de lo que avanza la obra (registros de metrado, vuelos del dron y
revisión de hallazgos). Funciona como git, en simple:

  borrador  = el estado vivo (registros.json, escaneo_ultimo.json, decisiones de la bitácora); lo editan los ingenieros.
  versión N = foto INMUTABLE que crea «Compartir cambios»: qué se registró, qué vio el dron, cuánto vale en S/,
              qué cambió respecto de la N-1, quién la compartió y un enlace para verla.

Cada versión guarda el hash de la anterior (cadena): si alguien edita un archivo a mano, verificar_cadena() lo detecta.
Para «ver» una versión no hay lógica nueva: vista(v) fija los registros (D.simulando) y el escaneo (contextvars) de la
foto, y todo lo que ya existe (panel, costos, auditoría, export, visor) responde con esa versión.

Archivos: estado/<obra>/avances/<N>.json, <N>.nube.npz (nube del visor, se reutiliza si no cambió) e indice.json.
"""
import contextlib
import contextvars
import hashlib
import json
import os
import secrets
import shutil
import time

from nexo_ia import bitacora, costos, escaneo
from nexo_ia import datos as D
from nexo.modulos.presupuestos.aplicacion import precios_vigentes as PV

_vista = contextvars.ContextVar("version_de_avance_en_vista", default=None)
_cache = {}


# ---------------------------------------------------------------- utilidades
def _dir():
    d = D.estado() / "avances"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str, separators=(",", ":"))


def _sha(texto):
    return hashlib.sha256(texto.encode("utf-8") if isinstance(texto, str) else texto).hexdigest()


def _escribir(ruta, obj):
    tmp = ruta.with_name(f".{ruta.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, default=str), encoding="utf-8")
    os.replace(tmp, ruta)


def indice():
    p = _dir() / "indice.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def ultima():
    i = indice()
    return leer(i[-1]["n"]) if i else None


def leer(n):
    p = _dir() / f"{int(n)}.json"
    if not p.exists():
        raise LookupError(f"No existe la versión de avance {n}")
    k = (str(p), p.stat().st_mtime_ns)
    if k not in _cache:
        if len(_cache) > 16:
            _cache.clear()
        _cache[k] = json.loads(p.read_text(encoding="utf-8"))
    return _cache[k]


def por_enlace(enlace):
    e = next((x for x in indice() if secrets.compare_digest(x["enlace"], str(enlace))), None)
    return leer(e["n"]) if e else None


# ---------------------------------------------------------------- la foto del borrador
def foto():
    """Lo que se versiona del borrador (fuera de una vista: los archivos vivos)."""
    return {"registros": D.leer_registros(), "escaneo": escaneo.ultimo(), "decisiones": bitacora.decisiones(),
            "precios": PV.vigentes()}


def _con_precios(f, fn):
    """Calcula `fn` con los P.U. que regían en la foto `f` (las fotos antiguas no los guardaban: usan los vigentes)."""
    if f.get("precios"):
        with PV.fijar(f["precios"]):
            return fn()
    return fn()


def _spi(reg, corte):
    p = costos.pv(corte)
    return round(costos.ev(hasta=corte, reg=reg) / p, 3) if p > 0 else None


def diferencia(a, b, corte=None):
    """Qué cambió de la foto `a` (None = nada) a la `b`: elementos, partidas, S/, SPI, dron y hallazgos revisados."""
    a = a or {"registros": {"elementos": {}, "global": ""}, "escaneo": None, "decisiones": {}}
    corte = corte or costos.corte_defecto()
    ra, rb = a["registros"], b["registros"]
    ta = {k: n.get("registro", "") for k, n in ra.get("elementos", {}).items() if n.get("registro")}
    tb = {k: n.get("registro", "") for k, n in rb.get("elementos", {}).items() if n.get("registro")}
    nuevos = sorted((int(k) for k in tb.keys() - ta.keys()))
    quitados = sorted((int(k) for k in ta.keys() - tb.keys()))
    cambiados = sorted(int(k) for k in ta.keys() & tb.keys() if ta[k] != tb[k])
    cant = {}
    for signo, reg in ((-1, ra), (1, rb)):
        for _, _, it, q in costos.movimientos(reg):
            cant[it] = cant.get(it, 0.0) + signo * q
    P = D.partidas()
    partidas = [{"item": it, "desc": P[it]["desc"] if it in P else "", "und": P[it]["und"] if it in P else "",
                 "cantidad": round(dq, 4), "monto_cd": costos.r2(dq * costos.pu(it))}
                for it, dq in sorted(cant.items()) if abs(dq) > 1e-9]
    ev_a, ev_b = _con_precios(a, lambda: costos.ev(reg=ra)), _con_precios(b, lambda: costos.ev(reg=rb))
    spi_a, spi_b = _con_precios(a, lambda: _spi(ra, corte)), _con_precios(b, lambda: _spi(rb, corte))
    pa, pb = (a.get("precios") or {}).get("n"), (b.get("precios") or {}).get("n")
    precios = None
    if a.get("precios") and b.get("precios") and pa != pb:
        cambiadas = sorted(it for it in set(a["precios"]["pu"]) | set(b["precios"]["pu"])
                           if a["precios"]["pu"].get(it) != b["precios"]["pu"].get(it))
        precios = {"antes": pa, "despues": pb, "partidas": cambiadas}
    dron = None
    ea, eb = a.get("escaneo") or {}, b.get("escaneo") or {}
    if eb and _sha(_canon(ea)) != _sha(_canon(eb)):
        cons = lambda e: set((e.get("ids_por_estado") or {}).get("construido", []))     # noqa: E731
        alr = lambda e: {x["id"] for x in e.get("alertas_valorizacion", [])}              # noqa: E731
        dron = {"fecha": eb.get("fecha"), "nombre": eb.get("nombre"),
                "avance_pct": ((eb.get("avance") or {}).get("total") or {}).get("avance_pct"),
                "avance_pct_antes": ((ea.get("avance") or {}).get("total") or {}).get("avance_pct"),
                "construidos_nuevos": sorted(cons(eb) - cons(ea)),
                "alertas_nuevas": sorted(alr(eb) - alr(ea)), "alertas_resueltas": sorted(alr(ea) - alr(eb)),
                "monto_propuesto": eb.get("monto_total")}
    da, db = a.get("decisiones") or {}, b.get("decisiones") or {}
    revisados = [{"id": h, "decision": (db.get(h) or {}).get("decision"), "usuario": (db.get(h) or {}).get("usuario")}
                 for h in sorted(set(da) | set(db)) if (da.get(h) or {}).get("decision") != (db.get(h) or {}).get("decision")]
    d_cd = costos.r2(ev_b - ev_a)
    d_bruta = costos.r2(costos.valorizacion(costos.r2(ev_b))["bruta"] - costos.valorizacion(costos.r2(ev_a))["bruta"])
    texto = []
    if nuevos or cambiados or quitados:
        partes = [f"{n} {t}" for n, t in ((len(nuevos), "elemento(s) con avance nuevo"), (len(cambiados), "corregido(s)"),
                                            (len(quitados), "quitado(s)")) if n]
        texto.append(", ".join(partes) + ": "
                     f"{'+' if d_cd >= 0 else '−'}S/ {abs(d_cd):,.2f} de costo directo ({'+' if d_bruta >= 0 else '−'}S/ {abs(d_bruta):,.2f} con GG, UT e IGV).")
    elif partidas:
        texto.append(f"{len(partidas)} partida(s) global(es) cambiadas: {'+' if d_cd >= 0 else '−'}S/ {abs(d_cd):,.2f} de costo directo.")
    if precios:
        texto.append(f"Precios unitarios: versión {precios['antes']} → {precios['despues']} "
                     f"({len(precios['partidas'])} partida(s): {', '.join(precios['partidas'][:5])}).")
    if spi_a != spi_b and spi_b is not None:
        texto.append(f"SPI al {corte}: {spi_a if spi_a is not None else '—'} → {spi_b}.")
    if dron:
        texto.append(f"Vuelo del dron del {dron['fecha']}: avance físico {dron['avance_pct']} %, "
                     f"{len(dron['construidos_nuevos'])} elemento(s) más construidos, {len(dron['alertas_nuevas'])} alerta(s) nueva(s)"
                     + (f", {len(dron['alertas_resueltas'])} resuelta(s)." if dron["alertas_resueltas"] else "."))
    if revisados:
        cuenta = {}
        for r in revisados:
            cuenta[r["decision"] or "pendiente"] = cuenta.get(r["decision"] or "pendiente", 0) + 1
        texto.append(f"{len(revisados)} hallazgo(s) revisado(s): " + ", ".join(f"{v} {k}" for k, v in sorted(cuenta.items())) + ".")
    return {"hay_cambios": bool(nuevos or cambiados or quitados or partidas or dron or revisados or precios), "corte": corte,
            "precios": precios,
            "elementos": {"nuevos": nuevos, "cambiados": cambiados, "quitados": quitados}, "partidas": partidas,
            "valorizado_cd": {"antes": costos.r2(ev_a), "despues": costos.r2(ev_b), "delta": d_cd}, "delta_bruta": d_bruta,
            "spi": {"antes": spi_a, "despues": spi_b}, "dron": dron, "hallazgos_revisados": revisados, "texto": texto}


def pendiente():
    """Lo que el borrador tiene y todavía no se compartió."""
    u = ultima()
    d = diferencia(u, foto())
    d["desde_version"] = u["n"] if u else None
    return d


# ---------------------------------------------------------------- compartir (crear versión)
def _hash(v):
    return _sha(_canon({k: x for k, x in v.items() if k != "hash"}))


def compartir(autor, nota="", auditoria=None, base_url=""):
    if _vista.get() is not None:
        raise PermissionError("Estás viendo una versión compartida: sal de la vista para compartir el borrador.")
    with D.candado("versiones"):
        idx = indice()
        ant = leer(idx[-1]["n"]) if idx else None
        f = foto()
        cambios = diferencia(ant, f)
        if ant and not cambios["hay_cambios"]:
            raise ValueError(f"No hay cambios desde la versión {ant['n']}: nada que compartir.")
        n = (idx[-1]["n"] + 1) if idx else 1
        nube, nube_sha = None, None
        src = escaneo.ruta_nube()
        if f["escaneo"] and src.exists():
            nube_sha = _sha(src.read_bytes())
            if ant and ant.get("nube_sha") == nube_sha:
                nube = ant["nube"]                       # la nube no cambió: se reutiliza el archivo
            else:
                nube = f"{n}.nube.npz"
                shutil.copyfile(src, _dir() / nube)
        m = D.actual()
        v = {"n": n, "fecha": time.strftime("%Y-%m-%dT%H:%M:%S"), "autor": str(autor or "anónimo")[:80], "nota": str(nota or "")[:500],
             "modelo": {"id": m.id, "version": m.version, "version_datos": m.huellas["version_datos"]},
             "enlace": secrets.token_urlsafe(9), **f, "nube": nube, "nube_sha": nube_sha,
             "resumen": costos.resumen(None, reg=f["registros"], escaneo_ultimo=f["escaneo"], auditoria=auditoria),
             "cambios": cambios, "hash_anterior": ant["hash"] if ant else None}
        v["hash"] = _hash(v)
        p = _dir() / f"{n}.json"
        if p.exists():
            raise FileExistsError(f"La versión {n} ya existe")
        _escribir(p, v)
        r = v["resumen"]
        idx.append({"n": n, "fecha": v["fecha"], "autor": v["autor"], "nota": v["nota"], "enlace": v["enlace"], "hash": v["hash"],
                    "corte": r["corte"], "valorizado": r["valorizado"], "spi": r["spi"], "delta_cd": cambios["valorizado_cd"]["delta"],
                    "dron": (f["escaneo"] or {}).get("fecha"), "precios": f["precios"]["n"], "texto": cambios["texto"]})
        _escribir(_dir() / "indice.json", idx)
    bitacora.anotar("compartir", n=n, autor=v["autor"], nota=v["nota"], hash=v["hash"][:16], valorizado=r["valorizado"],
                    delta_cd=cambios["valorizado_cd"]["delta"], elementos_nuevos=len(cambios["elementos"]["nuevos"]))
    return {"ok": True, "n": n, "fecha": v["fecha"], "autor": v["autor"], "enlace": v["enlace"],
            "enlace_url": f"{base_url}/v/{v['enlace']}", "hash": v["hash"], "cambios": cambios}


def verificar_cadena():
    """Recalcula el hash de cada versión y su enlace con la anterior (y la huella de la nube guardada)."""
    malas, prev = [], None
    for e in indice():
        try:
            v = leer(e["n"])
        except LookupError:
            malas.append({"n": e["n"], "motivo": "falta el archivo"})
            continue
        if _hash(v) != v.get("hash") or v["hash"] != e["hash"]:
            malas.append({"n": e["n"], "motivo": "el contenido no coincide con su huella (fue editado)"})
        if v.get("hash_anterior") != prev:
            malas.append({"n": e["n"], "motivo": "no encadena con la versión anterior"})
        if v.get("nube") and ((_dir() / v["nube"]).exists() is False or _sha((_dir() / v["nube"]).read_bytes()) != v.get("nube_sha")):
            malas.append({"n": e["n"], "motivo": "la nube de puntos guardada no coincide"})
        prev = v.get("hash")
    return {"integra": not malas, "problemas": malas, "versiones": len(indice())}


# ---------------------------------------------------------------- ver una versión
@contextlib.contextmanager
def vista(v):
    """Mientras dura, TODO lo que lea registros, escaneo o nube ve la versión `v` (solo memoria, solo lectura)."""
    t1 = _vista.set(v)
    t2 = escaneo._ultimo_sim.set(v.get("escaneo") or {})
    t3 = escaneo._nube_sim.set(_dir() / (v.get("nube") or "__sin_nube__"))
    try:
        with D.simulando(v["registros"]), (PV.fijar(v["precios"]) if v.get("precios") else contextlib.nullcontext()):
            yield v
    finally:
        escaneo._nube_sim.reset(t3)
        escaneo._ultimo_sim.reset(t2)
        _vista.reset(t1)


def en_vista():
    return _vista.get()


def decisiones():
    """Decisiones de hallazgos: las congeladas en la versión en vista, o las vivas de la bitácora."""
    v = _vista.get()
    return v.get("decisiones") or {} if v is not None else bitacora.decisiones()


def ficha(v):
    """La versión sin los datos pesados (para la API)."""
    out = {k: x for k, x in v.items() if k not in ("registros", "escaneo", "decisiones", "precios")}
    out["version_precios"] = (v.get("precios") or {}).get("n")
    return out
