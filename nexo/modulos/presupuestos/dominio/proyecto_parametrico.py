"""Motor puro para proyectos normalizados. Decimal, reglas explícitas y sin eval/IA/I/O."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP


def numero(valor):
    if valor is None or isinstance(valor, bool):
        raise ValueError("Dato obligatorio nulo o no numérico")
    n = Decimal(str(valor))
    if not n.is_finite() or n < 0:
        raise ValueError("Se requiere número finito no negativo")
    return n


def moneda(n):
    return numero(n).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)


def firmado(n):
    return Decimal(n).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)


def unidad(u):
    return {"m³": "m3", "m²": "m2", "und.": "und", "pto.": "pto"}.get(u, u)


def medir(regla, e, elementos, cuantias):
    def n(k):
        return numero(e.get(k))

    if regla in ("volumen_columna", "acero_columna"):
        cantidad = n("longitud_m") * n("ancho_m") * n("altura_m")
    elif regla in ("volumen_viga", "acero_viga"):
        if n("altura_m") < n("espesor_m"):
            raise ValueError("Espesor de losa superior al peralte")
        cantidad = n("longitud_m") * n("ancho_m") * (n("altura_m") - n("espesor_m"))
    elif regla in ("volumen_losa", "acero_losa"):
        cantidad = (n("area_bruta_m2") - n("area_huecos_m2")) * n("espesor_m")
    elif regla == "encofrado_columna":
        cantidad = 2 * (n("longitud_m") + n("ancho_m")) * n("altura_m")
    elif regla == "encofrado_viga":
        if n("altura_m") < n("espesor_m"):
            raise ValueError("Espesor de losa superior al peralte")
        cantidad = n("longitud_m") * (n("ancho_m") + 2 * (n("altura_m") - n("espesor_m")))
    elif regla == "encofrado_losa":
        proyeccion = Decimal(0)
        for otro in elementos:
            if otro.get("nivel") != e.get("nivel"):
                continue
            reglas = {m["regla"] for m in otro["mediciones"]}
            if reglas & {"volumen_columna", "volumen_viga"}:
                proyeccion += numero(otro.get("longitud_m")) * numero(otro.get("ancho_m"))
        cantidad = n("area_bruta_m2") - n("area_huecos_m2") - proyeccion
    elif regla == "muro_neto":
        vanos = [v for v in elementos if v.get("id_anfitrion") == e["id"]]
        cantidad = n("longitud_m") * n("altura_m") - sum(
            (numero(v.get("ancho_m")) * numero(v.get("altura_m")) for v in vanos), Decimal(0))
    elif regla == "area_rectangular":
        cantidad = n("ancho_m") * n("altura_m")
    elif regla == "area_declarada":
        cantidad = n("area_bruta_m2")
    elif regla == "longitud":
        cantidad = n("longitud_m")
    elif regla == "conteo":
        cantidad = n("cantidad")
        if cantidad != cantidad.to_integral_value():
            raise ValueError("Conteo fraccionario")
    else:
        raise ValueError("Regla no implementada: " + regla)
    if regla.startswith("acero_"):
        tipo = {"acero_columna": "columnas", "acero_viga": "vigas", "acero_losa": "losas"}[regla]
        cantidad *= numero(cuantias[tipo])
    return numero(cantidad)


FORMULAS = {
    "volumen_columna": "longitud_m × ancho_m × altura_m",
    "volumen_viga": "longitud_m × ancho_m × (altura_m − espesor_m); longitud ya libre",
    "volumen_losa": "(area_bruta_m2 − area_huecos_m2) × espesor_m",
    "encofrado_columna": "2 × (longitud_m + ancho_m) × altura_m",
    "encofrado_viga": "longitud_m × (ancho_m + 2 × (altura_m − espesor_m))",
    "encofrado_losa": "área neta − proyecciones de columnas y vigas libres del nivel",
    "muro_neto": "longitud_m × altura_m − áreas de vanos por id_anfitrion; una cara por acabado",
    "area_rectangular": "ancho_m × altura_m", "area_declarada": "area_bruta_m2",
    "longitud": "longitud_m", "conteo": "cantidad",
    "acero_columna": "volumen columna × cuantía columnas (estimación)",
    "acero_viga": "volumen viga × cuantía vigas (estimación)",
    "acero_losa": "volumen losa × cuantía losas (estimación)",
}


def presupuestar(proyecto, version):
    if version not in proyecto["versiones"]:
        raise ValueError("Versión desconocida")
    elementos = proyecto["versiones"][version]
    ids = [e["id"] for e in elementos]
    if any(not isinstance(i, str) or not i.strip() for i in ids):
        raise ValueError("Identificador externo de texto obligatorio")
    if len(ids) != len(set(ids)):
        raise ValueError("Identificadores duplicados en " + version)
    catalogo = {p["codigo"]: p for p in proyecto["catalogo"]}
    if len(catalogo) != len(proyecto["catalogo"]):
        raise ValueError("Códigos de catálogo duplicados")
    filas, bloqueos = [], []
    for e in elementos:
        problemas = []
        if e.get("version") != version:
            problemas.append("Versión del elemento incompatible")
        if e.get("id_anfitrion") and e["id_anfitrion"] not in ids:
            problemas.append("Anfitrión inexistente")
        if not e["mediciones"]:
            problemas.append("Sin correspondencia de partida/regla")
        temporales = []
        try:
            if problemas:
                raise ValueError("; ".join(problemas))
            for m in e["mediciones"]:
                codigo, regla = m["partida"], m["regla"]
                cat = catalogo[codigo]
                unidad_regla = ("kg" if regla.startswith("acero_") else
                                "m3" if regla.startswith("volumen_") else
                                "m" if regla == "longitud" else
                                None if regla == "conteo" else "m2")
                if unidad_regla and unidad(cat["unidad"]) != unidad_regla:
                    raise ValueError("Unidad de catálogo incompatible con regla")
                cantidad = medir(regla, e, elementos, proyecto["cuantias"])
                if regla == "conteo" and unidad(e.get("unidad_cantidad")) != unidad(cat["unidad"]):
                    raise ValueError("Unidad de conteo incompatible con catálogo")
                pu = numero(proyecto["precios"][version][codigo])
                relaciones = [x for x in elementos if x.get("id_anfitrion") == e["id"]]
                if regla == "encofrado_losa":
                    relaciones = [x for x in elementos if x.get("nivel") == e.get("nivel") and
                                  any(m["regla"] in ("volumen_columna", "volumen_viga") for m in x["mediciones"])]
                temporales.append({
                    "elemento": e["id"], "version": version, "partida": codigo,
                    "descripcion": cat["descripcion"], "unidad": cat["unidad"],
                    "cantidad": cantidad, "pu": pu, "importe_sin_redondear": cantidad * pu,
                    "importe": moneda(cantidad * pu), "regla": regla, "regla_version": "1",
                    "concepto": m.get("concepto", regla),
                    "formula": FORMULAS[regla], "fuente": e["fuente"],
                    "precio_fuente": {"catalogo": codigo, "version": version,
                                      "criterio": "Precio oficial V02 de acero" if version == "V02" and codigo == "EST-006"
                                      else "Catálogo oficial sin IGV"},
                    "parametros": proyecto["cuantias"] if regla.startswith("acero_") else {},
                    "variables": {k: v for k, v in e.items() if k.endswith(("_m", "_m2")) or k == "cantidad"},
                    "relacionados": [{"id": x["id"], "fuente": x["fuente"],
                                      "datos": {k: v for k, v in x.items() if k.endswith(("_m", "_m2"))}}
                                     for x in relaciones],
                    "estimado": regla.startswith("acero_"),
                })
            filas.extend(temporales)
        except (ValueError, KeyError) as ex:
            bloqueos.append({"elemento": e["id"], "motivo": str(ex), "fuente": e["fuente"]})
    # Redondear al final de cada partida, nunca sumar importes redondeados por elemento.
    grupos = defaultdict(lambda: {"cantidad": Decimal(0), "bruto": Decimal(0)})
    for f in filas:
        g = grupos[f["partida"]]
        g.update(partida=f["partida"], descripcion=f["descripcion"], unidad=f["unidad"], pu=f["pu"])
        g["cantidad"] += f["cantidad"]
        g["bruto"] += f["importe_sin_redondear"]
    partidas = [{k: v for k, v in g.items() if k != "bruto"} | {"importe": moneda(g["bruto"])}
                for _, g in sorted(grupos.items())]
    cd = sum((p["importe"] for p in partidas), Decimal(0))
    eco = proyecto["economia"]
    gg = moneda(cd * numero(eco["gastos_generales_pct_cd"]) / 100)
    utilidad = moneda(cd * numero(eco["utilidad_pct_cd"]) / 100)
    subtotal = cd + gg + utilidad
    igv = moneda(subtotal * numero(eco["igv_pct_subtotal"]) / 100)
    return {"version": version, "filas": filas, "partidas": partidas, "bloqueos": bloqueos,
            "completo": not bloqueos, "elementos": len(elementos),
            "economia": {"cd": cd, "gg": gg, "utilidad": utilidad, "subtotal": subtotal,
                         "igv": igv, "total": subtotal + igv},
            "redondeo": "Decimal HALF_UP; cantidades sin redondeo; importe por partida a 2 decimales; indirectos por concepto."}


def comparar(a, b):
    """Descomposición exacta por identidad + regla; reclasificación no es alta/baja."""
    def indice(p):
        out = {(f["elemento"], f["concepto"]): f for f in p["filas"]}
        if len(out) != len(p["filas"]):
            raise ValueError("Concepto repetido dentro del elemento")
        return out
    aa, bb = indice(a), indice(b)
    filas = []
    efectos = dict.fromkeys(("cantidad", "precio", "reclasificacion", "altas", "bajas"), Decimal(0))
    for key in sorted(aa.keys() | bb.keys()):
        x, y = aa.get(key), bb.get(key)
        c = dict.fromkeys(efectos, Decimal(0))
        if not x:
            c["altas"] = y["importe_sin_redondear"]
        elif not y:
            c["bajas"] = -x["importe_sin_redondear"]
        else:
            c["cantidad"] = (y["cantidad"] - x["cantidad"]) * x["pu"]
            tipo = "precio" if x["partida"] == y["partida"] else "reclasificacion"
            c[tipo] = y["cantidad"] * (y["pu"] - x["pu"])
        if any(c.values()) or (x and y and x["partida"] != y["partida"]):
            filas.append({"elemento": key[0], "concepto": key[1], "regla": (y or x)["regla"],
                          "antes": x, "despues": y, "efectos": c,
                          "delta": sum(c.values(), Decimal(0))})
        for k in efectos:
            efectos[k] += c[k]
    delta = b["economia"]["cd"] - a["economia"]["cd"]
    efectos = {k: firmado(v) for k, v in efectos.items()}
    efectos["redondeo"] = delta - sum(efectos.values(), Decimal(0))
    return {"a": a["version"], "b": b["version"], "filas": filas, "efectos": efectos,
            "delta_cd": delta, "reconciliado": sum(efectos.values()) == delta,
            "delta_total": b["economia"]["total"] - a["economia"]["total"],
            "parcial": not (a["completo"] and b["completo"]),
            "metodo": "Cantidad a PU anterior; precio/reclasificación a cantidad nueva; ajuste de redondeo separado."}


def auditar(registros, presupuesto):
    indice = {(f["elemento"], f["partida"]): f for f in presupuesto["filas"]}
    vistos, salida = set(), []
    for i, r in enumerate(registros):
        hallazgos = []
        key = tuple((k, str(r.get(k))) for k in ("id", "codigo", "unidad", "cantidad", "precio", "parcial_declarado"))
        if key in vistos:
            hallazgos.append({"tipo": "duplicidad", "motivo": "Registro idéntico previo; confirmar si corresponde excluirlo."})
        vistos.add(key)
        f = indice.get((r["id"], r["codigo"]))
        candidatas = [x for x in presupuesto["filas"] if x["elemento"] == r["id"]]
        if not r["codigo"]:
            hallazgos.append({"tipo": "partida_faltante", "motivo": "Asignación ausente; candidatas por reglas del elemento.",
                             "candidatas": sorted({x["partida"] for x in candidatas})})
        elif not f:
            hallazgos.append({"tipo": "partida_incompatible", "motivo": "No corresponde a una medición calculable del elemento."})
        if f:
            for campo, esperado, recibido in (
                ("unidad", unidad(f["unidad"]), unidad(r["unidad"])),
                ("cantidad", f["cantidad"], numero(r["cantidad"])),
                ("precio", f["pu"], numero(r["precio"])),
            ):
                if esperado != recibido:
                    hallazgos.append({"tipo": campo, "motivo": "Diferencia frente a metrado/catálogo V01.",
                                     "esperado": esperado, "recibido": recibido})
        if moneda(numero(r["cantidad"]) * numero(r["precio"])) != numero(r["parcial_declarado"]):
            hallazgos.append({"tipo": "aritmetica", "motivo": "Parcial declarado distinto de cantidad × precio.",
                             "esperado": moneda(numero(r["cantidad"]) * numero(r["precio"]))})
        salida.append({"fila": i + 2, "elemento": r["id"], "declarado": r, "hallazgos": hallazgos,
                       "referencia": f, "candidatas": candidatas if not f else [],
                       "fuente": {"archivo": "07_Presupuesto_con_Errores.xlsx", "hoja": "Registros", "fila": i + 2},
                       "estado": "revisar" if hallazgos else "sin_hallazgos"})
    return {"version_referencia": presupuesto["version"], "registros": salida,
            "con_hallazgos": sum(bool(x["hallazgos"]) for x in salida),
            "advertencia": "Hallazgos razonados, no clave oficial de respuestas. No se corrigen originales ni se acredita ahorro."}
