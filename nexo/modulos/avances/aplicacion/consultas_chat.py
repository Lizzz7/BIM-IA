"""Preguntas de costos y presupuesto en el chat del parte diario («¿cuánto llevamos valorizado?»).

Flujo híbrido (mismo principio que narrador y parte diario):
  1. Python calcula SIEMPRE toda la evidencia exacta (presupuesto, valorizaciones, capítulos, subcapítulos,
     partidas, escaneo de dron y hallazgos de auditoría) con las mismas fórmulas del panel.
  2. Si hay un LLM activo (p. ej. OpenAI), el modelo responde preguntas abiertas usando SOLO esa evidencia;
     su salida pasa por esquema JSON + verificador numérico anti-alucinación (texto y montos en soles).
  3. Sin LLM configurado —o si falla la red o la verificación tras reintento— responde el motor determinista.
"""
import json
import re
import threading

from nexo_ia import bitacora, costos, llm
from nexo_ia import datos as D
from nexo_ia.parte_diario import PAL_CLASE, _norm
from nexo_ia.verificador import verificar

INICIO_PREGUNTA = re.compile(
    r"^\s*(cuanto|cuantos|cuanta|cuantas|cual|cuales|que|como|quien|donde|estamos|vamos|dame|muestra|muestrame|"
    r"dime|resumen|resumeme|explica|explicame|compara|comparame|analiza)\b"
)
PREGUNTA = re.compile(
    r"^\s*(cuanto|cuantos|cuanta|cuantas|cual|cuales|que|como|quien|donde|estamos|vamos|dame|muestra|muestrame|"
    r"dime|resumen|resumeme|hay|explica|explicame|compara|comparame|analiza)\b"
    r"|\b(valoriz|presupuest|spi|atrasad|adelantad|saldo|riesgo|costo directo|costos|igv|utilidad|gastos generales"
    r"|programado|hallazg|cobrar|pagar|monto|plata|soles|capitulo|subcapitulo|partida)"
)

TEMAS = ["resumen", "valorizacion", "presupuesto", "plazo", "capitulo", "partida", "dron", "hallazgos"]
ESQUEMA = {
    "type": "object",
    "required": ["tema", "texto", "cifras"],
    "properties": {
        "tema": {"type": "string", "enum": TEMAS},
        "texto": {"type": "string", "maxLength": 4000},
        "cifras": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["etiqueta", "valor_soles"],
                "properties": {
                    "etiqueta": {"type": "string", "maxLength": 80},
                    "valor_soles": {"type": "number"},
                },
            },
        },
    },
}

SISTEMA = """Eres especialista en control de costos, presupuesto y valorizaciones de obra en Perú (S10, RNE).
Respondes consultas sobre presupuesto, valorización, plazo (SPI), capítulos, subcapítulos, partidas, escaneo de dron y auditoría BIM usando EXCLUSIVAMENTE el JSON de evidencia proporcionado.
Reglas estrictas:
- NO inventes ni estimes ningún número, porcentaje, metrado, código ni fecha. Usa únicamente cifras presentes en la evidencia (puedes redondear montos a 2 decimales).
- No hagas cálculos mentales: usa los montos, conteos ('resumen_partidas'), saldos, desfases y porcentajes ya calculados en la evidencia.
- Si preguntan por algo ausente en la evidencia (p. ej. aún no hay escaneo de dron o una partida no existe), indícalo con claridad sin inventar datos.
- Si capacidades.cronograma es falso, no hay programado, desfase, adelanto, atraso ni SPI calculables: no interpretes su ausencia como cero.
- Si piden listar un grupo grande de partidas (más de 10, p. ej. todas las no ejecutadas), da el conteo y monto exacto de 'resumen_partidas', resume por capítulo/subcapítulo y cita las principales por monto (máximo 8 a 10 partidas) en lugar de copiar decenas de filas.
- En 'texto': responde directo a la consulta en español técnico claro y conciso, citando montos con 'S/' (p. ej. S/ 12,345.67) y códigos/nombres cuando corresponda.
- En 'cifras': incluye de 0 a 4 indicadores clave que acompañen la respuesta; 'valor_soles' admite SOLO importes monetarios en soles (S/) tomados de la evidencia (nunca porcentajes, m³, kg, conteos ni SPI)."""

_cache = {}
_cache_lock = threading.Lock()


def es_pregunta(texto):
    t = _norm(texto)
    if "?" in texto or "¿" in texto:
        return True
    if INICIO_PREGUNTA.search(t):
        return True
    hay_trabajo = any(re.search(p, t) for p, _ in PAL_CLASE)
    return bool(PREGUNTA.search(t)) and not hay_trabajo


def _s(x):
    return "—" if x is None else f"S/ {x:,.2f}"


def responder_determinista(texto, r):
    """Motor determinista base y respaldo cuando no hay LLM o este no supera la verificación."""
    t = _norm(texto)
    cifras, tema = [], "resumen"
    item = next((it for it in sorted(D.partidas(), key=len, reverse=True)
                 if re.search(r"(?<![\w./-])" + re.escape(it) + r"(?![\w./-])", texto, re.I)), None)
    caps = {k: _norm(v) for k, v in (D.datos_base().get("capitulos") or {}).items() if len(k) == 2}
    puntaje = {k: sum(w in t for w in v.split() if len(w) > 4) for k, v in caps.items()}
    cap = min(puntaje, key=lambda k: (-puntaje[k], k)) if puntaje and max(puntaje.values()) else None
    if item:
        tema = "partida"
        it, p = item, D.partidas()[item]
        ej = sum(q for f, _, i, q in costos.movimientos() if i == it and f <= r["corte"])
        txt = (f"Partida {it} {p['desc'].lower()}: contrato {p['metrado']:,.2f} {p['und']} × {_s(p['pu'])} = {_s(p['metrado'] * p['pu'])}. "
               f"Ejecutado al {r['corte']}: {ej:,.2f} {p['und']} ({_s(ej * p['pu'])}); saldo {p['metrado'] - ej:,.2f} {p['und']} "
               f"({_s((p['metrado'] - ej) * p['pu'])}).")
        cifras = [("Contrato", p["metrado"] * p["pu"]), ("Ejecutado", ej * p["pu"]), ("Saldo", (p["metrado"] - ej) * p["pu"])]
    elif re.search(r"riesgo|dron|no (lo )?ve|verific|confirm", t):
        tema = "dron"
        d = r["dron"]
        if not d:
            txt = "Todavía no hay un escaneo del dron procesado para esta obra: súbelo en la pestaña Avance por dron o usa la simulación."
        else:
            txt = (f"Según el escaneo del {d['fecha']}: {_s(d['confirmado'])} de lo valorizado está confirmado por el dron, "
                   f"{_s(d['en_riesgo'])} está en riesgo ({d['n_alertas']} elemento(s) registrados que no se ven) y el dron propone "
                   f"{_s(d['por_valorizar'])} por valorizar.")
            cifras = [("Confirmado", d["confirmado"]), ("En riesgo", d["en_riesgo"]), ("Por valorizar", d["por_valorizar"])]
    elif re.search(r"hallazg|auditor|observac|error", t):
        tema = "hallazgos"
        h = r["hallazgos"] or {}
        txt = (f"La auditoría tiene {h.get('n_pendientes', 0)} hallazgo(s) sin revisar ({h.get('n_altas_pendientes', 0)} de severidad alta) "
               f"por {_s(h.get('pendiente'))}, y {h.get('n_aceptados', 0)} aceptado(s) por {_s(h.get('aceptado'))}. Revísalos en Control.")
        cifras = [("Pendiente", h.get("pendiente")), ("Aceptado", h.get("aceptado"))]
    elif re.search(r"spi|atras|adelant|tiempo|plazo|programado|cronograma", t):
        tema = "plazo"
        txt = (f"Al {r['corte']} se programó {_s(r['programado'])} ({r['programado_pct']} %) y se valorizó {_s(r['valorizado'])} "
               f"({r['avance_pct']} %): SPI {r['spi'] if r['spi'] is not None else '—'}, {r['estado_plazo'] or 'sin programado aún'}.")
        cifras = [("Programado", r["programado"]), ("Valorizado", r["valorizado"])]
        if not D.cronograma().get("actividades"):
            txt, cifras = "No se suministró cronograma. No se puede calcular SPI ni concluir atraso.", []
    elif re.search(r"presupuest|total|costo directo|igv|utilidad|gastos generales|contrato", t) and not re.search(r"\bmes\b", t):
        tema = "presupuesto"
        b = r["presupuesto"]
        txt = (f"Presupuesto: costo directo {_s(b['cd'])} + gastos generales {_s(b['gg'])} + utilidad {_s(b['ut'])} = {_s(b['subtotal'])}; "
                f"+ IGV {_s(b['igv'])} = {_s(b['bruta'])}. {r['modelo']['pct_modelo']} % del costo directo está vinculado a elementos del proyecto.")
        cifras = [("Costo directo", b["cd"]), ("Total con IGV", b["bruta"])]
    elif cap:
        tema = "capitulo"
        c = next(x for x in r["por_capitulo"] if x["capitulo"] == cap)
        txt = (f"Capítulo {cap} {c['nombre'].lower()}: presupuesto {_s(c['presupuesto'])}, valorizado {_s(c['valorizado'])} "
               f"({c['avance_pct']} %), saldo {_s(c['saldo'])}" + (f", en riesgo {_s(c['en_riesgo'])}." if c["en_riesgo"] else "."))
        cifras = [("Presupuesto", c["presupuesto"]), ("Valorizado", c["valorizado"]), ("Saldo", c["saldo"])]
    elif re.search(r"\bpartidas?\b|ejecutad|sin iniciar|pendient", t):
        tema = "partida"
        ej_it = {}
        for f, _, it, q in costos.movimientos():
            if f <= r["corte"]:
                ej_it[it] = ej_it.get(it, 0.0) + q
        todas = list(D.partidas().items())
        sin_ini = [(it, p) for it, p in todas if ej_it.get(it, 0.0) <= 1e-9]
        en_ej = [(it, p) for it, p in todas if 1e-9 < ej_it.get(it, 0.0) < p["metrado"] - 1e-9]
        comp = [(it, p) for it, p in todas if p["metrado"] > 0 and ej_it.get(it, 0.0) >= p["metrado"] - 1e-9]
        m_sin = costos.r2(sum(p["metrado"] * p["pu"] for _, p in sin_ini))
        txt = (f"Al {r['corte']}, de {len(todas)} partidas del presupuesto hay {len(sin_ini)} sin iniciar ({_s(m_sin)}), "
               f"{len(en_ej)} en ejecución y {len(comp)} completadas. Saldo total por ejecutar: {_s(r['saldo'])}.")
        cifras = [("Sin iniciar", m_sin), ("Valorizado", r["valorizado"]), ("Saldo total", r["saldo"])]
    else:
        tema = "valorizacion"
        per = r["periodo"] or {}
        vm = per.get("valorizacion_mes") or costos.valorizacion(0)
        txt = (f"Valorización N° {per.get('n', '—')} ({per.get('desde', '')} a {r['corte']}): costo directo {_s(per.get('valorizado_mes'))} "
               f"de {_s(per.get('programado_mes'))} programados; con GG, utilidad e IGV {_s(vm['bruta'])}. "
               f"Acumulado {_s(r['valorizado'])} ({r['avance_pct']} % del presupuesto); neto recomendado {_s(r['neto_recomendado'])}.")
        cifras = [("Mes (CD)", per.get("valorizado_mes")), ("Mes con IGV", vm["bruta"]), ("Acumulado", r["valorizado"]),
                  ("Neto recomendado", r["neto_recomendado"])]
    return {"tipo": "consulta", "tema": tema, "texto": txt, "corte": r["corte"],
            "cifras": [{"etiqueta": a, "valor": None if b is None else round(b, 2)} for a, b in cifras],
            "origen": "costos (determinista)"}


def _armar_evidencia(texto, r, auditoria=None):
    """Construye el contexto determinista completo y el conjunto de montos en soles válidos para verificar."""
    corte = r["corte"]
    movs = costos.movimientos()
    ej_item = {}
    for f, _, it, q in movs:
        if f <= corte:
            ej_item[it] = ej_item.get(it, 0.0) + q

    subcaps_def = {k: v for k, v in (D.datos_base().get("capitulos") or {}).items() if len(k) > 2}
    por_subcap = []
    for sc in sorted(subcaps_def):
        its_sc = [(it, p) for it, p in D.partidas().items() if it.startswith(sc + ".")]
        pr = sum(p["metrado"] * p["pu"] for _, p in its_sc)
        ej = sum(ej_item.get(it, 0.0) * p["pu"] for it, p in its_sc)
        sin_sc = sum(1 for it, _ in its_sc if ej_item.get(it, 0.0) <= 1e-9)
        por_subcap.append({"subcapitulo": sc, "nombre": subcaps_def[sc], "presupuesto": costos.r2(pr),
                           "valorizado": costos.r2(ej), "saldo": costos.r2(pr - ej),
                           "avance_pct": round(100 * ej / pr, 1) if pr else 0.0,
                           "partidas_total": len(its_sc), "partidas_sin_iniciar": sin_sc})

    por_cap_ev = []
    for c in r["por_capitulo"]:
        pref = c["capitulo"] + "."
        its_c = [(it, p) for it, p in D.partidas().items() if it.startswith(pref)]
        sin_c = sum(1 for it, _ in its_c if ej_item.get(it, 0.0) <= 1e-9)
        por_cap_ev.append({**c, "partidas_total": len(its_c), "partidas_sin_iniciar": sin_c})

    todas_partidas = []
    montos_extra = set()
    for it, p in sorted(D.partidas().items()):
        ej_u = ej_item.get(it, 0.0)
        contrato_s = costos.r2(p["metrado"] * p["pu"])
        ej_s = costos.r2(ej_u * p["pu"])
        saldo_s = costos.r2((p["metrado"] - ej_u) * p["pu"])
        montos_extra.update([p["metrado"] * p["pu"], ej_u * p["pu"], (p["metrado"] - ej_u) * p["pu"], costos.r2(contrato_s - ej_s)])
        todas_partidas.append({
            "item": it, "desc": p["desc"], "und": p["und"], "pu": round(p["pu"], 4),
            "metrado": round(p["metrado"], 4), "contrato_soles": contrato_s,
            "ejecutado_und": round(ej_u, 4), "ejecutado_soles": ej_s,
            "saldo_und": round(p["metrado"] - ej_u, 4), "saldo_soles": saldo_s,
            "avance_pct": round(100 * ej_u / p["metrado"], 1) if p["metrado"] else 0.0,
        })

    if len(todas_partidas) <= 80:
        partidas_ev = todas_partidas
    else:
        tn = _norm(texto)
        palabras = {w for w in re.findall(r"[a-z0-9.]+", tn) if len(w) > 3}
        elegidas = {x["item"] for x in todas_partidas if x["item"] in texto or any(w in _norm(x["desc"]) for w in palabras)}
        for clave in ("contrato_soles", "saldo_soles", "ejecutado_soles"):
            elegidas.update(x["item"] for x in sorted(todas_partidas, key=lambda z: -z[clave])[:15])
        partidas_ev = [x for x in todas_partidas if x["item"] in elegidas]

    sin_iniciar = [x for x in todas_partidas if x["ejecutado_und"] <= 1e-9]
    completadas = [x for x in todas_partidas if x["saldo_und"] <= 1e-9 and x["metrado"] > 0]
    en_ejecucion = [x for x in todas_partidas if x["ejecutado_und"] > 1e-9 and x["saldo_und"] > 1e-9]
    sin_iniciar_soles = costos.r2(sum(x["contrato_soles"] for x in sin_iniciar))
    en_ejecucion_saldo_soles = costos.r2(sum(x["saldo_soles"] for x in en_ejecucion))
    resumen_partidas = {
        "total_partidas": len(todas_partidas),
        "sin_iniciar": len(sin_iniciar),
        "sin_iniciar_soles": sin_iniciar_soles,
        "con_avance": len(todas_partidas) - len(sin_iniciar),
        "en_ejecucion": len(en_ejecucion),
        "en_ejecucion_saldo_soles": en_ejecucion_saldo_soles,
        "completadas": len(completadas),
    }

    val_acum = costos.valorizacion(r["valorizado"])
    val_saldo = costos.valorizacion(r["saldo"])
    desfase_cd = costos.r2(r["valorizado"] - r["programado"])
    atraso_cd = costos.r2(max(0.0, r["programado"] - r["valorizado"]))
    adelanto_cd = costos.r2(max(0.0, r["valorizado"] - r["programado"]))

    top_hallazgos = []
    if auditoria and auditoria.get("hallazgos"):
        pend = [h for h in auditoria["hallazgos"] if not h.get("decision") or h["decision"].get("decision") == "pendiente"]
        for h in sorted(pend, key=lambda x: -(x.get("impacto_soles") or 0.0))[:6]:
            top_hallazgos.append({"id": h["id"], "regla": h["regla"], "severidad": h["severidad"],
                                  "titulo": h["titulo"], "impacto_soles": h.get("impacto_soles")})

    evidencia = {
        "corte": corte,
        "moneda": "PEN (S/)",
        "presupuesto": r["presupuesto"],
        "avance_acumulado": {
            "programado_cd": r["programado"], "programado_pct": r["programado_pct"],
            "valorizado_cd": r["valorizado"], "valorizacion_acumulada": val_acum,
            "avance_pct": r["avance_pct"],
            "saldo_cd": r["saldo"], "saldo_bruto_con_igv": val_saldo["bruta"],
            "desfase_vs_programado_cd": desfase_cd, "atraso_cd": atraso_cd, "adelanto_cd": adelanto_cd,
            "spi": r["spi"], "estado_plazo": r["estado_plazo"],
            "neto_recomendado_cd": r["neto_recomendado"], "valorizacion_neta": r["valorizacion_neta"],
        },
        "periodo_actual": r["periodo"],
        "dron": r["dron"],
        "auditoria": {**(r["hallazgos"] or {}), "principales_pendientes": top_hallazgos} if (r["hallazgos"] or top_hallazgos) else None,
        "modelo_bim_5d": r["modelo"],
        "cambio_version": r["cambio_version"],
        "resumen_partidas": resumen_partidas,
        "por_capitulo": por_cap_ev,
        "por_subcapitulo": por_subcap,
        "partidas": partidas_ev,
    }
    evidencia["capacidades"] = {"cronograma":bool(D.cronograma().get("actividades")),
                                "dron":r["dron"] is not None}
    if not evidencia["capacidades"]["cronograma"]:
        for k in ("programado_cd","programado_pct","desfase_vs_programado_cd","atraso_cd","adelanto_cd"):
            evidencia["avance_acumulado"][k] = None

    montos_soles = {0.0, sin_iniciar_soles, en_ejecucion_saldo_soles, *montos_extra}

    def _agregar_vz(vz):
        if isinstance(vz, dict):
            for k in ("cd", "gg", "ut", "subtotal", "igv", "bruta"):
                if vz.get(k) is not None:
                    montos_soles.add(float(vz[k]))

    _agregar_vz(r["presupuesto"])
    _agregar_vz(val_acum)
    _agregar_vz(val_saldo)
    _agregar_vz(r["valorizacion_neta"])
    for v in (r["programado"], r["valorizado"], r["saldo"], desfase_cd, abs(desfase_cd), atraso_cd, adelanto_cd, r["neto_recomendado"]):
        if v is not None:
            montos_soles.add(float(v))
    if r["periodo"]:
        for k in ("programado_mes", "valorizado_mes"):
            if r["periodo"].get(k) is not None:
                montos_soles.add(float(r["periodo"][k]))
        _agregar_vz(r["periodo"].get("valorizacion_mes"))
    if r["dron"]:
        for k in ("confirmado", "en_riesgo", "sin_verificar", "por_valorizar", "por_valorizar_inferido"):
            if r["dron"].get(k) is not None:
                montos_soles.add(float(r["dron"][k]))
    if r["hallazgos"]:
        for k in ("pendiente", "aceptado", "aceptado_sin_dron"):
            if r["hallazgos"].get(k) is not None:
                montos_soles.add(float(r["hallazgos"][k]))
    for h in top_hallazgos:
        if h.get("impacto_soles") is not None:
            montos_soles.add(float(h["impacto_soles"]))
    if r["modelo"]:
        for k in ("cd_modelo", "cd_global"):
            if r["modelo"].get(k) is not None:
                montos_soles.add(float(r["modelo"][k]))
    if r["cambio_version"]:
        for k in ("cd_anterior", "cd", "diferencia"):
            if r["cambio_version"].get(k) is not None:
                montos_soles.add(float(r["cambio_version"][k]))
    for fila in r["por_capitulo"] + por_subcap:
        for k in ("presupuesto", "valorizado", "saldo", "en_riesgo"):
            if fila.get(k) is not None:
                montos_soles.add(float(fila[k]))
    for p in todas_partidas:
        for k in ("pu", "contrato_soles", "ejecutado_soles", "saldo_soles"):
            montos_soles.add(float(p[k]))

    return evidencia, montos_soles, montos_extra


def _monto_respaldado(val, montos_soles):
    return any(round(m, 2) == round(val, 2) or (m and abs(val - m) / abs(m) <= 0.005) for m in montos_soles)


def responder(texto, corte=None, escaneo_ultimo=None, auditoria=None, usar_llm=True, forzar=False):
    r = costos.resumen(corte, escaneo_ultimo=escaneo_ultimo, auditoria=auditoria)
    base = responder_determinista(texto, r)
    if D.datos_base().get("capacidades", {}).get("presupuesto") is False:
        return {**base, "texto":"No se suministró presupuesto para este proyecto.", "cifras":[]}
    if base["tema"] == "plazo" and not D.cronograma().get("actividades"):
        return base
    if not (usar_llm and llm.disponible()):
        return base

    evidencia, montos_soles, montos_extra = _armar_evidencia(texto, r, auditoria=auditoria)
    return redactar_con_evidencia(texto, base, evidencia, montos_soles, montos_extra, forzar)


def redactar_con_evidencia(texto, base, evidencia, montos_soles, montos_extra=(), forzar=False):
    """La misma verificación LLM para adaptadores que ya tienen una fotografía autorizada."""
    if not llm.disponible():
        return base
    huella_ev = bitacora.huella(evidencia)
    clave_cache = (D.actual().id, D.huellas()["version_datos"], base["corte"], huella_ev,
                   llm.PROVEEDOR, llm.MODELO, id(llm._chat), _norm(texto).strip())
    with _cache_lock:
        if not forzar and clave_cache in _cache:
            return {**_cache[clave_cache], "cache": True}

    def chequeo(obj):
        ver = verificar(obj["texto"], evidencia, montos_extra)
        return [f"el número '{x}' en 'texto' no figura en la evidencia" for x in ver["sin_respaldo"]]

    pedido_usuario = json.dumps({"pregunta": texto, "evidencia": evidencia}, ensure_ascii=False, separators=(",", ":"))
    try:
        obj, meta = llm.pedir_json(SISTEMA, pedido_usuario, ESQUEMA, chequeo)
    except llm.ErrorLLM as e:
        return {**base, "origen": f"costos determinista (error LLM: {e})",
                "proveedor": llm.PROVEEDOR, "modelo": llm.MODELO}

    if not meta["aceptado"]:
        ver_fallo = verificar(obj["texto"], evidencia, montos_extra) if obj and "texto" in obj else {"ok": False, "numeros": [], "sin_respaldo": []}
        return {**base, "origen": "costos determinista (el LLM no pasó la verificación)",
                "proveedor": meta.get("proveedor"), "modelo": meta.get("modelo"),
                "verificacion": ver_fallo, "ms": meta.get("ms"), "intentos": meta.get("intentos")}

    ver = verificar(obj["texto"], evidencia, montos_extra)
    if not ver["ok"]:
        return {**base, "origen":"costos determinista (cifras sin respaldo)", "verificacion":ver}
    cifras_limpias = [{"etiqueta": c["etiqueta"], "valor": round(float(c["valor_soles"]), 2)}
                      for c in obj["cifras"] if _monto_respaldado(float(c["valor_soles"]), montos_soles)][:4]
    out = {
        "tipo": "consulta",
        "tema": obj["tema"],
        "texto": obj["texto"],
        "corte": base["corte"],
        "cifras": cifras_limpias,
        "origen": "llm",
        "proveedor": meta.get("proveedor"),
        "modelo": meta.get("modelo"),
        "verificacion": ver,
        "huella_entrada": huella_ev,
        "version_datos": D.huellas()["version_datos"],
        "ms": meta.get("ms"),
    }
    with _cache_lock:
        _cache[clave_cache] = out
    return out
