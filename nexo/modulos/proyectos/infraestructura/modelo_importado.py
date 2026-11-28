"""Traduce el contrato neutral al panel histórico sin fabricar archivos Revit."""
from functools import cached_property
import json
from .repositorio_archivos import Modelo


class ModeloImportado(Modelo):
    def __init__(self, manifiesto, archivos):
        super().__init__(manifiesto["id"], manifiesto["version"], archivos,
                         nombre=manifiesto["nombre"], publicado=manifiesto.get("publicado"),
                         origen="Importación IFC/CSV/JSON")

    def faltantes(self):
        return [] if self.F.get("normalizado") and self.F["normalizado"].is_file() else ["normalizado"]

    @cached_property
    def normal(self):
        return json.loads(self.F["normalizado"].read_text(encoding="utf-8"))

    @cached_property
    def huellas(self):
        from .repositorio_archivos import _sha
        digest = _sha(self.F["normalizado"])
        return {"instantanea": digest, "version_datos": digest}

    @cached_property
    def instantanea(self):
        n = self.normal
        elementos = [{"id": e["alias"], "id_original": e["id"], "tipo": e["tipo"],
                      "nivel": e["nivel"], "grupo": e["grupo"], "existe": True,
                      "paquete": "", "sector": "", "actividad": "", "fecha_prog": "",
                      "registro": "", "obs": "", "fuente": e["fuente"],
                      "partidas": [{**v, "metrado": float(v["metrado"])} for v in e["partidas"]]}
                     for e in n["elementos"]]
        datos = {"ok": True, "modelo": self.nombre, "inicio": n["inicio"],
                 "pie": {k: float(v) for k, v in n["pie"].items()},
                 "niveles": [{"nombre": nivel, "cota": None} for nivel in sorted({e["nivel"] for e in elementos})],
                 "capitulos": {p["item"].split(".")[0]: "Presupuesto importado" for p in n["partidas"]},
                 "partidas": [{**p, "metrado": float(p["metrado"]), "pu": float(p["pu"])} for p in n["partidas"]],
                 "elementos": elementos, "registroGlobal": "", "parametrosFaltan": [],
                 "capacidades": n["capacidades"], "advertencias": n["advertencias"], "fuentes": n["fuentes"],
                 "importado": True}
        return {"datos": datos, "geo": {"elementos": n["geometria"], "origen": "Geometría suministrada, sin reconstrucción"}}

    @cached_property
    def cronograma(self):
        return {"inicio": self.normal["inicio"], "actividades": [], "elementos": {}, "periodos": [],
                "feriados": [], "paquetes": {}, "disponible": False}

    @cached_property
    def metrados_modelo(self):
        return {}

    @cached_property
    def auditoria_modelo(self):
        return {"solapes": []}

    @cached_property
    def actividades_por_elemento(self):
        return {}

    @cached_property
    def apu(self):
        return {}
