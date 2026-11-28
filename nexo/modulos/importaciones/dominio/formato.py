"""Contrato neutral v1. Validación pura: sin HTTP, archivos, Revit ni base de datos."""
from decimal import Decimal, InvalidOperation
from datetime import date
import hashlib
import math
import re

ESQUEMA = "nexo-proyecto/1"
MAX_FILAS = 100000


def texto(valor, campo, limite=250):
    if not isinstance(valor, (str, int)) or isinstance(valor, bool):
        raise ValueError(f"{campo}: se esperaba texto.")
    valor = str(valor).strip()
    if not valor or len(valor) > limite or any(c in valor for c in "\x00\r\n"):
        raise ValueError(f"{campo}: vacío, demasiado largo o contiene separadores reservados.")
    return valor


def numero(valor, campo):
    try:
        if isinstance(valor, bool) or valor is None:
            raise ValueError()
        # Una coma decimal se acepta, pero no separadores de miles ambiguos.
        d = Decimal(str(valor).strip().replace(",", "."))
        if not d.is_finite() or d < 0 or d > Decimal("1e15") or d.as_tuple().exponent < -12:
            raise ValueError()
        return str(d)
    except (InvalidOperation, ValueError):
        raise ValueError(f"{campo}: número no negativo inválido; no use separadores de miles.") from None


def alias(identificador):
    """Alias técnico estable y seguro en JavaScript, independiente de Revit."""
    return int(hashlib.sha256(identificador.encode()).hexdigest()[:12], 16) + 1


def normalizar(partidas, elementos, vinculos, geometria, inicio=None, pie=None):
    if not partidas and not elementos:
        raise ValueError("No hay partidas ni elementos importables.")
    if any(len(x) > MAX_FILAS for x in (partidas, elementos, vinculos)):
        raise ValueError(f"Se admiten hasta {MAX_FILAS} filas por colección.")
    if inicio:
        try:
            date.fromisoformat(inicio)
        except (TypeError, ValueError):
            raise ValueError("Inicio: use una fecha aaaa-mm-dd.") from None
    ps, es, enlaces = {}, {}, set()
    for n, p in enumerate(partidas, 1):
        if not isinstance(p, dict):
            raise ValueError(f"Partida {n}: se esperaba un objeto.")
        item = texto(p.get("item"), f"Partida {n}: código", 80)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", item):
            raise ValueError(f"Código de partida {item}: use letras, números, punto, guion, guion bajo o barra.")
        if item in ps:
            raise ValueError(f"Partida duplicada: {item}. Consolide las filas antes de importar.")
        ps[item] = {"item": item, "desc": texto(p.get("desc"), f"{item}: descripción"),
                    "und": texto(p.get("und"), f"{item}: unidad", 30),
                    "metrado": numero(p.get("metrado"), f"{item}: cantidad"),
                    "pu": numero(p.get("pu"), f"{item}: precio unitario"),
                    "fuente": p.get("fuente", "")}
    ids = set()
    for n, e in enumerate(elementos, 1):
        if not isinstance(e, dict):
            raise ValueError(f"Elemento {n}: se esperaba un objeto.")
        eid = texto(e.get("id"), f"Elemento {n}: id", 120)
        aid = alias(eid)
        if eid in es or aid in ids:
            raise ValueError(f"Identificador de elemento repetido: {eid}.")
        ids.add(aid)
        es[eid] = {"id": eid, "alias": aid, "tipo": texto(e.get("tipo") or eid, f"{eid}: tipo"),
                   "nivel": texto(e.get("nivel") or "Sin nivel", f"{eid}: nivel"),
                   "grupo": texto(e.get("grupo") or "Sin clasificar", f"{eid}: grupo"),
                   "partidas": [], "fuente": e.get("fuente", "")}
    totales = {}
    for v in vinculos:
        if not isinstance(v, dict):
            raise ValueError("Vínculo: se esperaba un objeto.")
        eid, item = str(v.get("elemento_id", "")), str(v.get("item", ""))
        if eid not in es or item not in ps:
            raise ValueError(f"Vínculo {eid} / {item}: elemento o partida inexistente.")
        if (eid, item) in enlaces:
            raise ValueError(f"Vínculo duplicado: {eid} / {item}.")
        if v.get("und") and str(v["und"]).strip().casefold() != ps[item]["und"].casefold():
            raise ValueError(f"Vínculo {eid} / {item}: unidad incompatible con el presupuesto.")
        enlaces.add((eid, item))
        cantidad = numero(v.get("metrado"), f"{eid}/{item}: cantidad")
        totales[item] = totales.get(item, Decimal(0)) + Decimal(cantidad)
        es[eid]["partidas"].append({"item": item, "metrado": cantidad,
                                    "clase": "otro"})
    geo = []
    vistos = set()
    for g in geometria:
        if not isinstance(g, dict):
            raise ValueError("Geometría: se esperaba un objeto.")
        eid = str(g.get("id", ""))
        vertices = g.get("v")
        if eid not in es or eid in vistos:
            raise ValueError(f"Geometría: identificador desconocido o repetido: {eid}.")
        if not isinstance(vertices, list) or not vertices or len(vertices) % 9:
            raise ValueError(f"Geometría {eid}: se esperan triángulos planos (9 coordenadas por cara).")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in vertices):
            raise ValueError(f"Geometría {eid}: coordenada no válida.")
        if any(abs(v) > 1e9 for v in vertices):
            raise ValueError(f"Geometría {eid}: coordenada fuera del rango admitido (±1e9 metros).")
        vistos.add(eid)
        geo.append({"id": es[eid]["alias"], "id_original": eid, "v": vertices})
    tasas = {}
    if pie is not None and not isinstance(pie, dict):
        raise ValueError("pie: se esperaba un objeto con gg, ut e igv.")
    for k in ("gg", "ut", "igv"):
        tasas[k] = numero((pie or {}).get(k, 0), k)
        if Decimal(tasas[k]) > 1:
            raise ValueError(f"{k}: use una fracción entre 0 y 1, no un porcentaje.")
    advertencias = ["No se suministró cronograma: no se calcula cumplimiento del plazo ni SPI.",
                    "Importes en PEN. La importación no acredita ejecución ni aprueba pagos."]
    if not inicio:
        advertencias.append("Sin fecha de inicio: seleccione una fecha antes de confirmar.")
    if not pie:
        advertencias.append("No se suministraron indirectos ni IGV: no se añaden al costo directo.")
    if not geo:
        advertencias.append("Sin geometría: el visor y el contraste por dron no están disponibles.")
    if not ps:
        advertencias.append("Sin presupuesto: faltan cantidades contractuales y precios para valorizar.")
    if es and not enlaces:
        advertencias.append("Elementos sin partidas vinculadas: no se infieren correspondencias. Cargue vínculos explícitos.")
    for p in ps.values():
        vinculada = totales.get(p["item"], Decimal(0))
        if vinculada and vinculada != Decimal(p["metrado"]):
            advertencias.append(f"{p['item']}: cantidad vinculada {vinculada} distinta de la contractual {p['metrado']}.")
    return {"esquema": ESQUEMA, "inicio": inicio, "pie": tasas,
            "partidas": list(ps.values()), "elementos": list(es.values()), "geometria": geo,
            "advertencias": advertencias,
            "capacidades": {"presupuesto": bool(ps), "registro_manual": bool(ps), "cronograma": False,
                             "geometria": bool(geo), "vinculos": bool(enlaces), "dron": False}}
