"""El proyecto oficial implementa el MISMO contrato del panel y su visor existente.

Los enteros son alias técnicos estables entre V01/V02, no IDs de Revit.
Los identificadores externos y la evidencia se conservan sin transformación.
"""
from collections import defaultdict
from functools import cached_property
import hashlib
import json

from nexo.modulos.proyectos.infraestructura.repositorio_archivos import Modelo
from .adaptador import DIRECTORIO, cargar
from nexo.modulos.proyectos.aplicacion.desafio import procesar


def caja(x0, y0, z0, x1, y1, z1):
    puntos = [(x0,y0,z0), (x1,y0,z0), (x1,y1,z0), (x0,y1,z0),
              (x0,y0,z1), (x1,y0,z1), (x1,y1,z1), (x0,y1,z1)]
    caras = ((0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,1,5),(0,5,4),
             (1,2,6),(1,6,5),(2,3,7),(2,7,6),(3,0,4),(3,4,7))
    return [float(c) for cara in caras for i in cara for c in puntos[i]]


def geometria(elementos, alias, huecos):
    salida = []
    for e in elementos:
        f = e["familia"]
        if f == "Columna":
            x, y, z = (float(e[k]) for k in ("x1_m", "y1_m", "z1_m"))
            a, b, h = (float(e[k]) for k in ("longitud_m", "ancho_m", "altura_m"))
            vertices = caja(x-a/2, y-b/2, z, x+a/2, y+b/2, z+h)
        elif f in ("Viga X", "Viga Y"):
            x = (float(e["x1_m"]) + float(e["x2_m"])) / 2
            y = (float(e["y1_m"]) + float(e["y2_m"])) / 2
            largo, ancho = float(e["longitud_m"]), float(e["ancho_m"])
            dx, dy = (largo/2, ancho/2) if f == "Viga X" else (ancho/2, largo/2)
            z = float(e["z1_m"])
            vertices = caja(x-dx, y-dy, z-float(e["altura_m"]), x+dx, y+dy, z-float(e["espesor_m"]))
        elif f == "Losa":
            # X=ancho 15m; Y=largo 24m. Z suministrada es cara superior.
            xs = sorted({0., float(e["ancho_m"])} | {float(h[k]) for h in huecos for k in ("x_min", "x_max")})
            ys = sorted({0., float(e["longitud_m"])} | {float(h[k]) for h in huecos for k in ("y_min", "y_max")})
            vertices = []
            for xa, xb in zip(xs, xs[1:]):
                for ya, yb in zip(ys, ys[1:]):
                    if any(float(h["x_min"]) <= (xa+xb)/2 <= float(h["x_max"]) and
                           float(h["y_min"]) <= (ya+yb)/2 <= float(h["y_max"]) for h in huecos):
                        continue
                    z = float(e["z1_m"])
                    vertices += caja(xa, ya, z-float(e["espesor_m"]), xb, yb, z)
        else:
            continue  # La muestra ARQ/MEP no tiene coordenadas: no inventar ubicación.
        salida.append({"id": alias[e["id"]], "id_original": e["id"], "v": vertices})
    return {"elementos": salida, "origen": "Reconstrucción paramétrica académica, no IFC ni levantamiento",
            "sin_geometria": len(elementos) - len(salida)}


class ModeloDesafio(Modelo):
    def __init__(self, version, proyecto, resultado):
        super().__init__("desafio-3", version, {}, nombre=proyecto["nombre"], origen="Paquete oficial del Desafío 3")
        self.proyecto, self.resultado = proyecto, resultado
        ids = sorted({e["id"] for els in proyecto["versiones"].values() for e in els})
        self.alias = {id_: i+1 for i, id_ in enumerate(ids)}

    def faltantes(self):
        return []

    @cached_property
    def huellas(self):
        digest = hashlib.sha256("".join(f["sha256"] for f in self.proyecto["fuentes"]).encode()).hexdigest()[:12]
        return {"instantanea": digest, "version_datos": digest}

    @cached_property
    def instantanea(self):
        p = self.resultado["presupuestos"][self.version]
        por_elemento = defaultdict(list)
        for f in p["filas"]:
            clase = ("concreto" if f["regla"].startswith("volumen_") else
                     "acero" if f["regla"].startswith("acero_") else
                     "encofrado" if f["regla"].startswith("encofrado_") else
                     "muro" if f["partida"] == "ARQ-001" else "otro")
            por_elemento[f["elemento"]].append({"item": f["partida"], "clase": clase,
                                               "metrado": float(f["cantidad"])})
        elementos = [{
            "id": self.alias[e["id"]], "id_original": e["id"], "existe": True,
            "nivel": f"Nivel {e['nivel']}", "tipo": f"{e['familia']} · {e['id']}",
            "grupo": e["especialidad"], "paquete": f"N{e['nivel']}", "sector": e.get("departamento") or "",
            "actividad": "", "fecha_prog": "", "partidas": por_elemento[e["id"]],
            "registro": "", "obs": "", "fuente": e["fuente"],
        } for e in self.proyecto["versiones"][self.version]]
        eco = self.proyecto["economia"]
        datos = {
            "ok": True, "modelo": f"{self.nombre} · {self.version}", "inicio": self.proyecto["fecha"],
            "pie": {"gg": eco["gastos_generales_pct_cd"]/100, "ut": eco["utilidad_pct_cd"]/100,
                    "igv": eco["igv_pct_subtotal"]/100},
            "niveles": [{"nombre": f"Nivel {i}", "cota": (i-1)*3} for i in range(1,5)],
            "capitulos": {"EST": "Estructuras", "ARQ": "Arquitectura", "SAN": "Sanitarias", "ELE": "Eléctricas"},
            "partidas": [{"item": f["partida"], "desc": f["descripcion"], "und": f["unidad"],
                          "metrado": float(f["cantidad"]), "pu": float(f["pu"]),
                          "importe_oficial": str(f["importe"])} for f in p["partidas"]],
            "elementos": elementos, "registroGlobal": "", "parametrosFaltan": [], "archivoRegistros": "",
            "capacidades": {"cronograma": False, "geometria": "estructuras", "captura_real": False,
                            "registro_manual": True},
            "advertencias": self.proyecto["limites"],
            "inicio_es_referencia": True,
        }
        return {"datos": datos, "geo": geometria(self.proyecto["versiones"][self.version], self.alias,
                                                self.proyecto["geometria"]["huecos"])}

    @cached_property
    def geometria_bytes(self):
        return json.dumps(self.instantanea["geo"], ensure_ascii=False).encode()

    @cached_property
    def cronograma(self):
        return {"inicio": self.proyecto["fecha"], "actividades": [], "elementos": {}, "periodos": [],
                "feriados": [], "paquetes": {}, "disponible": False}

    @cached_property
    def metrados_modelo(self):
        return {}

    @cached_property
    def auditoria_modelo(self):
        return {}

    @cached_property
    def actividades_por_elemento(self):
        return {}

    @cached_property
    def apu(self):
        return {}


def modelos(directorio=DIRECTORIO):
    proyecto = cargar(directorio)
    resultado = procesar(lambda: proyecto)
    return [ModeloDesafio(v, proyecto, resultado) for v in proyecto["versiones"]]
