"""Auditoría con cobertura explícita para fuentes neutrales; no ejecuta reglas Revit."""
from nexo.modulos.auditoria.aplicacion.analizar import hallazgo
from nexo.modulos.avances.dominio.reglas import sumas


def auditar(modelo, registros):
    hall = []
    partidas = modelo.partidas
    por_elemento = {str(e["id"]): e for e in modelo.elementos.values()}
    for eid, nodo in registros.get("elementos", {}).items():
        e = por_elemento.get(eid)
        if not e:
            continue
        referencias = {p["item"]: p["metrado"] for p in e["partidas"]}
        for item, cantidad in sumas(nodo.get("registro", "")).items():
            if item in referencias and cantidad > referencias[item] + 0.001:
                hall.append(hallazgo("I01", "Mayor metrado", "determinista", "alta",
                    f"{e['tipo']}: {item} supera la cantidad de referencia", [e["id"]], partidas=[item],
                    impacto=(cantidad-referencias[item])*partidas[item]["pu"],
                    evidencia={"fuente": "Registro local y vínculo importado", "valores": {
                        "acumulado": cantidad, "referencia": referencias[item], "pu": partidas[item]["pu"]}}))
    for item, cantidad in sumas(registros.get("global", "")).items():
        if item in partidas and cantidad > partidas[item]["metrado"] + 0.001:
            p = partidas[item]
            hall.append(hallazgo("I01", "Mayor metrado", "determinista", "alta",
                f"{item}: acumulado superior al presupuesto", [], partidas=[item],
                impacto=(cantidad-p["metrado"])*p["pu"], evidencia={"fuente": p.get("fuente"),
                    "valores": {"acumulado": cantidad, "referencia": p["metrado"], "pu": p["pu"]}}))
    resumen = {}
    for h in hall:
        r = resumen.setdefault(h["regla"], {"nombre": h["nombre"], "metodo": h["metodo"], "n": 0, "impacto_soles": 0})
        r["n"] += 1
        r["impacto_soles"] = round(r["impacto_soles"] + (h["impacto_soles"] or 0), 2)
    return {"version_datos": modelo.huellas["version_datos"], "huellas": modelo.huellas,
            "hallazgos": hall, "resumen": resumen, "modelos": {},
            "impacto_total_soles": round(sum(h["impacto_soles"] or 0 for h in hall), 2),
            "cobertura": {"evaluadas": ["Mayor metrado sobre cantidades importadas"],
                          "no_evaluadas": ["Solapes", "Materiales Revit", "Secuencia sin cronograma", "Clasificación ML"]}}
