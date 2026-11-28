"""JSON neutral v1 y tablas de partidas con alias. No acepta rutas ni código."""
import json
from nexo.integraciones.csv.importar import ALIAS, clave


def leer(contenido, nombre):
    def pares(valores):
        salida = {}
        for k, v in valores:
            if k in salida:
                raise ValueError(f"{nombre}: clave JSON duplicada: {k}.")
            salida[k] = v
        return salida
    try:
        d = json.loads(contenido.decode("utf-8-sig"), object_pairs_hook=pares,
                       parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"Número JSON inválido: {x}")))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise ValueError(f"{nombre}: JSON UTF-8 no válido.") from None
    if isinstance(d, list):
        d = {"partidas": d}
    if not isinstance(d, dict):
        raise ValueError(f"{nombre}: se esperaba un objeto o una lista de partidas.")
    if d.get("esquema", "nexo-proyecto/1") != "nexo-proyecto/1":
        raise ValueError(f"{nombre}: versión de esquema no soportada.")
    permitidas = {"esquema", "partidas", "elementos", "vinculos", "geometria", "inicio", "pie"}
    if set(d) - permitidas:
        raise ValueError(f"{nombre}: campos desconocidos: {', '.join(sorted(set(d)-permitidas))}. Consulte el formato neutral.")
    for k in ("partidas", "elementos", "vinculos", "geometria"):
        if not isinstance(d.get(k, []), list):
            raise ValueError(f"{nombre}: {k} debe ser una lista.")
    partidas = []
    for i, p in enumerate(d.get("partidas", []), 1):
        if not isinstance(p, dict):
            raise ValueError(f"{nombre}: partida {i} no válida.")
        fila = {}
        for campo in ("item", "desc", "und", "metrado", "pu"):
            candidatos = [k for k in p if clave(k) in ALIAS[campo]]
            if len(candidatos) != 1:
                raise ValueError(f"{nombre}: partida {i}, campo {campo} ausente o ambiguo.")
            fila[campo] = p[candidatos[0]]
        partidas.append({**fila, "fuente": f"{nombre}#partidas/{i}"})
    salida = {**d, "partidas": partidas}
    salida["elementos"] = [{**e, "fuente": f"{nombre}#elementos/{i}"} if isinstance(e, dict) else e
                          for i, e in enumerate(d.get("elementos", []), 1)]
    return salida, {"tipo": "json", "errores": []}
