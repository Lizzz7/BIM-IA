"""Casos de uso sobre un puerto de proyecto; sin conocimiento de Excel ni HTTP."""
from decimal import Decimal
from time import perf_counter

from nexo.modulos.presupuestos.dominio.proyecto_parametrico import (
    auditar, comparar, moneda, numero, presupuestar,
)


def procesar(cargar_proyecto):
    inicio = perf_counter()
    proyecto = cargar_proyecto()
    presupuestos = {v: presupuestar(proyecto, v) for v in proyecto["versiones"]}
    apus = []
    for apu in proyecto["apu"]:
        total = sum((numero(r["consumo"]) * numero(r["precio"]) for r in apu["recursos"]), Decimal(0))
        apus.append({**apu, "calculado": moneda(total)})
    return {
        "proyecto": {k: proyecto[k] for k in ("id", "nombre", "proyecto", "fuentes", "limites", "economia", "contraste")},
        "presupuestos": presupuestos,
        "auditoria": auditar(proyecto["auditoria"], presupuestos["V01"]),
        "comparacion": comparar(presupuestos["V01"], presupuestos["V02"]),
        "apu": apus, "cambios_declarados": proyecto["cambios"],
        "metricas": {
            "procesamiento_ms": round((perf_counter() - inicio) * 1000, 2),
            "productividad": "Pendiente de ensayo manual/asistido de alcance equivalente; latencia no equivale a ahorro de tiempo.",
            "precision": "Ver referencia independiente y tolerancias en tests/test_desafio_3.py.",
        },
    }


def evidencia_elemento(resultado, elemento):
    evidencia = {v: [f for f in p["filas"] if f["elemento"] == elemento]
                 for v, p in resultado["presupuestos"].items()}
    if not any(evidencia.values()):
        raise LookupError("Elemento no encontrado")
    return evidencia
