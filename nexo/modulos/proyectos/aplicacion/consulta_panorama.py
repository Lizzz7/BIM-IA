"""Consulta sin escritura sobre el mismo panorama autorizado que ve el usuario."""
import re


def responder(texto, panorama):
    from nexo.modulos.avances.aplicacion.consultas_chat import redactar_con_evidencia
    p = panorama
    base = {"tipo":"consulta","tema":"presupuesto","origen":"costos determinista",
            "corte":p["corte"],"cifras":[]}
    if p.get("publicacion_pendiente"):
        return {**base,"texto":"El ingeniero aún no compartió una versión de este proyecto."}
    b = p["presupuesto"]
    sol = lambda n: f"S/ {n:,.2f}"
    if re.search(r"spi|plazo|cronograma|atras", texto, re.I):
        return {**base,"tema":"plazo","texto":"Este proyecto no suministra cronograma. No se puede calcular SPI ni concluir atraso."}
    if re.search(r"dron|nube|vuelo", texto, re.I):
        return {**base,"tema":"dron","texto":"Este proyecto no suministra evidencia de dron compatible. No se infiere ejecución a partir del presupuesto."}
    if re.search(r"hallazgo|error|observaci|auditor", texto, re.I):
        n = sum(h["n"] for h in p["hallazgos"])
        base.update(tema="hallazgos", texto=f"El panorama presenta {n} observaciones del alcance revisado. Consulta sus fuentes y decisiones en Control; no equivalen a pérdida ni ahorro.")
    elif re.search(r"valoriz|saldo|avance", texto, re.I):
        base.update(tema="valorizacion",
                    texto=f"Los registros manuales al {p['corte']} representan {sol(p['valorizado'])} de costo directo; saldo {sol(p['saldo'])}. No son ejecución certificada ni aprobación de pago.",
                    cifras=[{"etiqueta":"Valorizado (CD)","valor":p["valorizado"]},{"etiqueta":"Saldo (CD)","valor":p["saldo"]}])
    else:
        base.update(texto=f"Presupuesto del proyecto seleccionado: costo directo {sol(b['cd'])}; total con los indirectos suministrados {sol(b['bruta'])}. Para registrar ejecución utiliza Partidas o el visor; esta consulta no modifica avances.",
                    cifras=[{"etiqueta":"Costo directo","valor":b["cd"]},{"etiqueta":"Total","valor":b["bruta"]}])
    montos = {b[k] for k in ("cd","gg","ut","subtotal","igv","bruta")} | {p["valorizado"],p["saldo"]}
    return redactar_con_evidencia(texto, base, {"pregunta":texto,"panorama":p,
        "limites":"Sin cronograma ni dron. No confundir presupuesto con ejecución. No aprobar ni registrar datos."}, montos)
