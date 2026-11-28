"""Catálogo oficial por el mismo puerto que consume Cotizaciones y variaciones."""
from copy import deepcopy


class CatalogoDesafio:
    def __init__(self, modelo):
        self.modelo = modelo

    def listar(self):
        return [{"id": "actual", "nombre": "Versión seleccionada del desafío"}] + [
            {"id": v, "nombre": "Presupuesto oficial " + v} for v in self.modelo.proyecto["versiones"]]

    def leer(self, identificador):
        version = self.modelo.version if identificador == "actual" else identificador
        if version not in self.modelo.resultado["presupuestos"]:
            raise ValueError("Versión de presupuesto no permitida")
        p = self.modelo.resultado["presupuestos"][version]
        apus, recursos = {}, {}
        for apu in self.modelo.proyecto["apu"]:
            lineas = []
            for i, r in enumerate(apu["recursos"], 1):
                codigo = f"{apu['codigo']}-R{i:02}"
                linea = {"codigo": codigo, "desc": r["recurso"], "und": r["unidad"],
                         "cantidad": str(r["consumo"]), "precio": str(r["precio"]),
                         "fuente": f"06_APU.xlsx#{apu['codigo']}!fila{i+1}"}
                lineas.append(linea)
                # MO afecta herramientas (%MO): no cotizar sin recalcular esa dependencia.
                # No se inventa consumo de cemento dentro del mortero compuesto.
                if r["unidad"] not in ("hh", "% MO"):
                    recursos[codigo] = {"codigo": codigo, "desc": f"{r['recurso']} · {apu['codigo']}",
                                        "und": r["unidad"], "precio": str(r["precio"]),
                                        "fuente": linea["fuente"]}
            apus[apu["codigo"]] = lineas
        return {
            "fuente": {"archivo": "Presupuesto oficial " + version, "version": version,
                       "sha256": self.modelo.huellas["version_datos"]},
            "partidas": [{"item": f["partida"], "desc": f["descripcion"], "und": f["unidad"],
                          "metrado": str(f["cantidad"]), "pu": str(f["pu"])} for f in p["partidas"]],
            "apu": deepcopy(apus), "recursos": recursos,
        }
