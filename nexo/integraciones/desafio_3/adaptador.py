"""JSON oficial → contrato de proyecto. CSV/Excel son copias, no nuevas cantidades."""
from copy import deepcopy
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from .contraste import contrastar


RAIZ = Path(__file__).resolve().parents[3]
DIRECTORIO = RAIZ / "desafio_3"

# La correspondencia externa vive aquí, no en el motor de cálculo.
MAPA = {
    "Columna": [("EST-003", "volumen_columna"), ("EST-007", "encofrado_columna"),
                ("EST-006", "acero_columna")],
    "Viga X": [("EST-004", "volumen_viga"), ("EST-008", "encofrado_viga"),
               ("EST-006", "acero_viga")],
    "Viga Y": [("EST-004", "volumen_viga"), ("EST-008", "encofrado_viga"),
               ("EST-006", "acero_viga")],
    "Losa": [("EST-005", "volumen_losa"), ("EST-009", "encofrado_losa"),
             ("EST-006", "acero_losa")],
    "Muro exterior": [(f"ARQ-{i:03}", "muro_neto") for i in range(1, 6)],
    "Puerta": [("ARQ-009", "conteo")],
    "Ventana": [("ARQ-010", "area_rectangular")],
    'Agua fría ½"': [("SAN-001", "longitud")],
    'Agua fría ¾"': [("SAN-002", "longitud")],
    'Desagüe 2"': [("SAN-003", "longitud")],
    'Desagüe 4"': [("SAN-004", "longitud")],
    **{f: [(f"SAN-{i:03}", "conteo")] for i, f in enumerate(
        ("Inodoro", "Lavatorio", "Lavadero de cocina", "Ducha"), 5)},
    **{f: [(f"ELE-{i:03}", "conteo")] for i, f in enumerate(
        ("Salida de alumbrado", "Salida de tomacorriente", "Salida de interruptor",
         "Tablero de distribución", "Luminaria LED", "Salida de comunicaciones"), 1)},
}


def cargar(directorio=DIRECTORIO):
    directorio = Path(directorio)
    archivo = directorio / "09_Datos_del_Proyecto.json"
    original = json.loads(archivo.read_text(encoding="utf-8"), parse_float=Decimal)
    precios, fuentes_precios, contraste = contrastar(original, directorio)
    fuentes = [{"archivo": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                "bytes": p.stat().st_size} for p in sorted(directorio.iterdir()) if p.is_file()]
    versiones = {}
    for version, elementos in original["versiones"].items():
        normalizados = []
        for i, dato in enumerate(elementos):
            e = deepcopy(dato)
            familia = e["familia"]
            asignaciones = MAPA.get(familia, [])
            if familia in ("Piso dormitorio", "Piso sala-comedor"):
                codigo = {"Cerámico": "ARQ-006", "Porcelanato": "ARQ-007"}.get(e.get("material"))
                asignaciones = [(codigo, "area_declarada")] if codigo else []
            e["mediciones"] = [{"partida": c, "regla": r,
                                "concepto": f"{r}:{c}" if r == "muro_neto" else r}
                               for c, r in asignaciones]
            e["fuente"] = {"archivo": archivo.name, "clave": f"/versiones/{version}/{i}",
                           "origen": e.get("origen")}
            normalizados.append(e)
        versiones[version] = normalizados
    return {
        "id": "desafio-3", "nombre": "Desafío 3 · Multifamiliar Arequipa",
        "fecha": original["fecha"], "geometria": original["geometria"],
        "proyecto": original["proyecto"], "economia": original["economia"],
        "catalogo": original["catalogo"], "versiones": versiones, "fuentes": fuentes,
        "precios": precios, "fuentes_precios": fuentes_precios, "contraste": contraste,
        "cuantias": original["reglas"]["acero_estimado_kg_m3"],
        "auditoria": original["auditoria"]["registros"], "apu": original["apu"],
        "cambios": original["cambios"],
        "limites": [
            "Alcance académico: estructuras y muestra arquitectónica/MEP; no es presupuesto total de obra.",
            "Acero estimado por cuantías, no despiece de armaduras.",
            "Sin cimentaciones, escaleras, cronograma, avance real ni evaluación de rentabilidad.",
            "Cemento no actualizado: el mortero compuesto no desagrega su consumo.",
            "JSON como fuente de cálculo; CSV/Excel no se suman ni se interpretan como nuevos elementos.",
        ],
    }
