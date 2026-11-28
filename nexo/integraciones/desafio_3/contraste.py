"""Contraste completo de tablas solapadas. Conflictos bloquean, nunca se suman."""
import csv
from decimal import Decimal


def contrastar(datos, directorio):
    from openpyxl import load_workbook

    celdas = 0

    def igual(a, b, origen):
        nonlocal celdas
        celdas += 1
        if a == "":
            a = None
        if isinstance(b, (int, float, Decimal)) and not isinstance(b, bool):
            try:
                coincide = a is not None and abs(Decimal(str(a)) - Decimal(str(b))) <= Decimal("1e-12")
            except Exception:
                coincide = False
        else:
            coincide = a == b
        if not coincide:
            raise ValueError(f"Conflicto entre fuentes en {origen}: {a!r} != {b!r}")

    def tabla(filas, esperadas, columnas, origen):
        if len(filas) != len(esperadas):
            raise ValueError("Número de registros incompatible: " + origen)
        for i, (fila, esperado) in enumerate(zip(filas, esperadas), 2):
            for j, clave in enumerate(columnas):
                igual(fila[j], esperado.get(clave), f"{origen}!fila{i}/{clave}")

    with (directorio / "04_Elementos_BIM.csv").open(encoding="utf-8-sig", newline="") as f:
        lector = csv.DictReader(f)
        csv_filas = list(lector)
        tabla([list(r.values()) for r in csv_filas], datos["versiones"]["V01"],
              lector.fieldnames, "04_Elementos_BIM.csv")

    def libro(nombre):
        return load_workbook(directorio / nombre, read_only=True, data_only=True)

    def filas(w, hoja):
        return list(w[hoja].values)

    w = libro("05_Catalogo_de_Partidas.xlsx")
    try:
        tabla(filas(w, "Catalogo")[1:], datos["catalogo"],
              ("codigo", "descripcion", "unidad", "precio"), "05/Catalogo")
    finally:
        w.close()
    w = libro("07_Presupuesto_con_Errores.xlsx")
    try:
        tabla(filas(w, "Registros")[1:], datos["auditoria"]["registros"],
              ("id", "codigo", "unidad", "cantidad", "precio", "parcial_declarado"), "07/Registros")
        tabla(filas(w, "Catalogo")[1:], datos["catalogo"],
              ("codigo", "descripcion", "unidad", "precio"), "07/Catalogo")
    finally:
        w.close()
    w = libro("06_APU.xlsx")
    try:
        for apu in datos["apu"]:
            # Solo recursos; filas TOTAL y separadores no constituyen recursos nuevos.
            tabla(filas(w, apu["codigo"])[1:1 + len(apu["recursos"])], apu["recursos"],
                  ("recurso", "unidad", "consumo", "precio"), "06/" + apu["codigo"])
    finally:
        w.close()
    w = libro("08_Modificaciones_del_Proyecto.xlsx")
    try:
        for version in datos["versiones"]:
            contenido = filas(w, "Elementos_" + version)
            tabla(contenido[1:], datos["versiones"][version], contenido[0], "08/Elementos_" + version)
        tabla(filas(w, "Cambios")[1:], datos["cambios"],
              ("elemento", "alcance", "variable", "V01", "V02"), "08/Cambios")
        precios = {v: {} for v in datos["versiones"]}
        fuentes_precios = {v: {} for v in datos["versiones"]}
        catalogo = {p["codigo"]: p for p in datos["catalogo"]}
        precios_filas = filas(w, "Precios")[1:]
        if len(precios_filas) != len(catalogo):
            raise ValueError("Catálogo de precios incompleto")
        acero = next(c for c in datos["cambios"] if c["elemento"] == "Acero")
        for i, (codigo, unidad, p1, p2) in enumerate(precios_filas, 2):
            if codigo not in catalogo or codigo in precios["V01"]:
                raise ValueError("Código desconocido o duplicado en precios")
            igual(unidad, catalogo[codigo]["unidad"], f"08/Precios/{i}/unidad")
            igual(p1, catalogo[codigo]["precio"], f"08/Precios/{i}/V01")
            igual(p2, acero["V02"] if codigo == "EST-006" else p1, f"08/Precios/{i}/V02")
            precios["V01"][codigo], precios["V02"][codigo] = Decimal(str(p1)), Decimal(str(p2))
            for v, columna in (("V01", "C"), ("V02", "D")):
                fuentes_precios[v][codigo] = {"archivo": "08_Modificaciones_del_Proyecto.xlsx",
                                              "hoja": "Precios", "celda": f"{columna}{i}"}
    finally:
        w.close()
    return precios, fuentes_precios, {"estado": "concordante", "celdas_comparadas": celdas,
                     "tolerancia_numerica": "1e-12 (serialización Excel/CSV; no tolerancia de ingeniería)",
                     "metodo": "Comparación fila/campo de CSV, catálogo, APU, auditoría, elementos, cambios y precios contra JSON."}
