"""Puente con Revit: lo único del sistema que conoce los formatos de archivo del complemento (2_Complemento_Revit).

NEXO no abre .rvt ni modifica el complemento. Intercambia los MISMOS archivos JSON que ya usan Revit y Dynamo:

  Revit → NEXO   registros_<modelo>.json  (avance registrado desde el panel abierto en Revit)  → importar_avance()
  NEXO → Revit   registros_<modelo>.json  (avance de una versión compartida)                    → /api/registros.json?avance=N
  NEXO → Revit   parametros_revit_<modelo>.json con el P.U. VIGENTE y VZ_Monto_Contractual recalculado
                 (lo leen Cargar_Parametros_NEXO_NO.dyn o NexoAplicarVZ)                       → parametros_revit()
  control        elementos con avance que ya no existen en el modelo (ElementId cambió)       → huerfanos()
"""
import io
import json
import zipfile

from nexo_ia import costos
from nexo_ia import datos as D
from nexo.modulos.presupuestos.aplicacion import precios_vigentes as PV

# en parametros_revit, cada partida del elemento suma en uno de los 3 montos que Revit guarda (el ladrillo del techo va
# con el acero y el concreto del muro con el concreto: así lo arma cronograma_nexo.py, verificado al céntimo ±0.03)
CLASE_A_MONTO = {"concreto": "monto_concreto", "encofrado": "monto_encofrado", "acero": "monto_acero",
                 "ladrillo": "monto_acero", "muro": "monto_concreto"}


def _parametros_base():
    p = D.actual().F.get("parametros")
    if not p or not p.exists():
        raise LookupError("Este modelo no tiene parametros_revit_<modelo>.json publicado.")
    return json.loads(p.read_text(encoding="utf-8"))


def parametros_revit():
    """parametros_revit_<modelo>.json con el P.U. vigente. Si no hay precios aprobados, es idéntico al original.
    El monto de cada elemento se ajusta SOLO por la diferencia de precio (monto + metrado × ΔP.U.), así no aparecen
    diferencias de redondeo en lo que no cambió."""
    d = _parametros_base()
    v = PV.vigentes()
    pu_base = {p["item"]: p["pu"] for p in d["partidas"]}
    delta = {it: v["pu"][it] - pu for it, pu in pu_base.items() if it in v["pu"] and abs(v["pu"][it] - pu) > 1e-9}
    if not delta:
        return d, {"version_precios": v["n"], "partidas_cambiadas": 0, "elementos_cambiados": 0, "delta_monto": 0.0}
    for p in d["partidas"]:
        if p["item"] in delta:
            p["pu_contrato"], p["pu"] = p["pu"], v["pu"][p["item"]]
    n_el, total = 0, 0.0
    for e in d["elementos"]:
        cambio = False
        for p in e.get("partidas", []):
            if p["item"] in delta:
                campo = CLASE_A_MONTO.get(p["clase"], "monto_concreto")
                dm = p["metrado"] * delta[p["item"]]
                e[campo] = costos.r2(e[campo] + dm)
                total += dm
                cambio = True
        n_el += cambio
    d["generado"] = f"{d.get('generado', '')} · precios vigentes v{v['n']} ({(v['fecha'] or '')[:10]}, {v['autor']})"
    d["nota"] = (d.get("nota") or "") + f" P.U. vigentes: versión de precios {v['n']} aprobada en NEXO."
    d["version_precios"] = v["n"]
    return d, {"version_precios": v["n"], "partidas_cambiadas": len(delta), "elementos_cambiados": n_el, "delta_monto": costos.r2(total)}


LEEME = """NEXO OBRA · paquete para Revit ({modelo}, precios vigentes v{n})

Contiene parametros_revit_{modelo}.json con el P.U. vigente y VZ_Monto_Contractual recalculado
({partidas} partida(s) con precio nuevo, {elementos} elemento(s) con monto nuevo, Δ {delta} S/ de costo directo).

Opción A · Dynamo (recomendada, se puede repetir):
  1. Abre {modelo}.rvt y Cargar_Parametros_NEXO_NO.dyn.
  2. En IN[0] pon la ruta de este parametros_revit_{modelo}.json y ejecuta. Solo actualiza valores VZ_.

Opción B · complemento NexoAplicarVZ (se aplica solo al abrir Revit):
  1. Copia parametros_revit_{modelo}.json a una carpeta fija (p. ej. C:\\NEXO\\).
  2. Copia aplicar.json junto a NexoAplicarVZ.dll y cambia "datos" por la ruta completa del paso 1.
  3. Abre Revit con el modelo: aplica una vez (clave «{clave}») y lo anota en nexo_aplicar_vz.log.

El avance (metrados ejecutados) NO va al modelo: va en registros_{modelo}.json (Configuración › Versiones de avance › ⬇ Revit).
"""


def paquete_zip():
    d, info = parametros_revit()
    m = d["modelo"]
    clave = f"{m}-precios-v{info['version_precios']}"
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"parametros_revit_{m}.json", json.dumps(d, ensure_ascii=False, indent=1))
        z.writestr("aplicar.json", json.dumps({"clave": clave, "datos": f"C:\\NEXO\\parametros_revit_{m}.json"}, indent=1))
        z.writestr("LEEME.txt", LEEME.format(modelo=m, n=info["version_precios"], partidas=info["partidas_cambiadas"],
                                             elementos=info["elementos_cambiados"], delta=f"{info['delta_monto']:,.2f}", clave=clave))
    return b.getvalue(), info


# ---------------------------------------------------------------- avance Revit ↔ NEXO
def _validar_registros(reg):
    if not isinstance(reg, dict) or not isinstance(reg.get("elementos", {}), dict):
        raise ValueError("No es un registros_<modelo>.json (falta «elementos»).")
    out = {"elementos": {}, "global": str(reg.get("global") or "")}
    for k, n in reg["elementos"].items():
        if not str(k).isdigit() or not isinstance(n, dict):
            raise ValueError(f"Elemento no válido: {k}")
        out["elementos"][str(k)] = {"registro": str(n.get("registro") or ""), "obs": str(n.get("obs") or "")}
    return out


def importar_avance(reg, aplicar=False, usuario=""):
    """Trae el avance registrado en Revit. Primero muestra qué cambia (misma diferencia que «Compartir cambios»);
    con aplicar=True lo vuelve borrador de NEXO (el anterior queda en la última versión compartida y en la bitácora)."""
    from nexo.modulos.avances.aplicacion import versiones
    from nexo_ia import bitacora
    from nexo_ia.metrado import guardar_registros
    nuevo = _validar_registros(reg)
    actual = D.leer_registros()
    dif = versiones.diferencia({"registros": actual, "escaneo": None, "decisiones": {}},
                               {"registros": nuevo, "escaneo": None, "decisiones": {}})
    fuera = [int(k) for k in nuevo["elementos"] if int(k) not in D.elementos() and nuevo["elementos"][k]["registro"]]
    res = {"ok": True, "aplicado": False, "cambios": dif, "elementos_fuera_del_modelo": fuera}
    if aplicar and dif["hay_cambios"]:
        with D.candado("registros"):
            guardar_registros({**nuevo, "_solicitudes": D.leer_registros().get("_solicitudes", {})})   # conserva recibos de idempotencia
        bitacora.anotar("importar_avance_revit", usuario=usuario, delta_cd=dif["valorizado_cd"]["delta"],
                        elementos=len(dif["elementos"]["nuevos"]) + len(dif["elementos"]["cambiados"]))
        res["aplicado"] = True
    return res


def huerfanos():
    """Elementos con avance registrado que NO existen en esta versión del modelo (Revit cambió su ElementId)."""
    E = D.elementos()
    reg = D.leer_registros()
    out = []
    for k, n in reg["elementos"].items():
        if n.get("registro") and int(k) not in E:
            monto = sum(q * costos.pu(it) for _, it, q in D.parsear(n["registro"]))
            out.append({"id": int(k), "monto_cd": costos.r2(monto)})
    return {"modelo": D.actual().resumen(), "huerfanos": out, "monto_cd": costos.r2(sum(x["monto_cd"] for x in out)),
            "nota": "Su avance no se cuenta en costos. Causa típica: el elemento se borró y se volvió a crear en Revit."}
