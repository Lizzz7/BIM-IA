"""CSV UTF-8 con columnas explícitas o alias conocidos. Nunca adivina cantidades."""
import csv
import io
import unicodedata

ALIAS = {
    "item": ("item", "codigo", "codigo_partida", "partida"),
    "desc": ("desc", "descripcion", "description"),
    "und": ("und", "unidad", "unit"),
    "metrado": ("metrado", "cantidad", "quantity"),
    "pu": ("pu", "precio_unitario", "precio", "unit_price"),
    "id": ("id", "guid", "globalid", "element_id"),
    "tipo": ("tipo", "nombre", "name"),
    "nivel": ("nivel", "level"),
    "grupo": ("grupo", "categoria", "class"),
    "elemento_id": ("elemento_id", "guid", "element_id"),
}
CAMPOS = {"presupuesto": ("item", "desc", "und", "metrado", "pu"),
          "elementos": ("id", "tipo", "nivel", "grupo"),
          "vinculos": ("elemento_id", "item", "metrado", "und")}
REQUERIDOS = {"presupuesto": {"item", "desc", "und", "metrado", "pu"},
              "elementos": {"id"}, "vinculos": {"elemento_id", "item", "metrado"}}


def clave(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s.casefold().strip()) if not unicodedata.combining(c)).replace(" ", "_")


def leer(contenido, nombre, tipo="presupuesto", mapeo=None):
    if tipo not in CAMPOS:
        raise ValueError("Tipo CSV desconocido: presupuesto, elementos o vinculos.")
    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError(f"{nombre}: convierta el CSV a UTF-8.") from None
    try:
        dialecto = csv.Sniffer().sniff(texto[:8192], delimiters=",;\t")
    except csv.Error:
        dialecto = csv.excel
    lector = csv.DictReader(io.StringIO(texto), dialect=dialecto)
    try:
        columnas = lector.fieldnames or []
    except csv.Error as ex:
        raise ValueError(f"{nombre}: cabecera CSV no válida ({ex}).") from None
    if not columnas or len(columnas) != len(set(columnas)) or len({clave(c) for c in columnas}) != len(columnas):
        raise ValueError(f"{nombre}: cabeceras vacías o duplicadas.")
    mapeo = mapeo or {}
    if not isinstance(mapeo, dict) or any(k not in CAMPOS[tipo] for k in mapeo):
        raise ValueError("Mapeo de columnas no válido.")
    mapa = {}
    for campo in CAMPOS[tipo]:
        candidatas = [c for c in columnas if clave(c) in ALIAS[campo]]
        mapa[campo] = mapeo[campo] if campo in mapeo else (candidatas[0] if len(candidatas) == 1 else "")
        if mapa[campo] and mapa[campo] not in columnas:
            raise ValueError(f"{nombre}: columna inexistente: {mapa[campo]}.")
    errores = [f"{nombre}: asigne una columna para {c}." for c in sorted(REQUERIDOS[tipo]) if not mapa[c]]
    filas = []
    try:
        for n, fila in enumerate(lector, 2):
            if n > 100001:
                raise ValueError("CSV supera las 100000 filas.")
            if None in fila or any(v is None for v in fila.values()):
                raise ValueError(f"{nombre}, fila {n}: número de columnas incorrecto.")
            if not any(v.strip() for v in fila.values()):
                continue
            filas.append({**{c: fila[col].strip() for c, col in mapa.items() if col},
                          "fuente": f"{nombre}#fila={n}"})
    except csv.Error as ex:
        raise ValueError(f"{nombre}: CSV no válido o campo demasiado largo ({ex}).") from None
    if not filas:
        errores.append(f"{nombre}: no contiene filas.")
    return {"partidas" if tipo == "presupuesto" else tipo: filas}, {
        "columnas": columnas, "mapeo": mapa, "tipo": tipo, "errores": errores}
