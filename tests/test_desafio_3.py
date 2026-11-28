"""Referencia independiente calculada con fórmulas oficiales, no con el motor.

Tolerancias: cantidades <= 0.000001 en unidad correspondiente; dinero <= S/0.01;
IDs, controles, conteos y reconciliación exactos. No es validación de obra real.
"""
import csv
from copy import deepcopy
from decimal import Decimal as D
import hashlib
import shutil
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

from nexo.bootstrap import procesar_desafio
from nexo.integraciones.desafio_3.adaptador import cargar, DIRECTORIO
from nexo.modulos.presupuestos.dominio.proyecto_parametrico import (
    auditar, comparar, moneda, numero, presupuestar,
)
from nexo.modulos.proyectos.infraestructura.publicaciones_desafio import ArchivoProyecto


class CalculosTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proyecto = cargar()
        cls.resultado = procesar_desafio()

    def test_fuentes_ids_y_nulos(self):
        self.assertEqual(len(self.proyecto["fuentes"]), 9)
        for f in self.proyecto["fuentes"]:
            self.assertEqual(hashlib.sha256((DIRECTORIO / f["archivo"]).read_bytes()).hexdigest(), f["sha256"])
        for elementos in self.proyecto["versiones"].values():
            self.assertEqual(len(elementos), 520)
            self.assertEqual(len({e["id"] for e in elementos}), 520)
        self.assertIsNone(self.proyecto["versiones"]["V01"][0]["espesor_m"])
        with (DIRECTORIO / "04_Elementos_BIM.csv").open(encoding="utf-8-sig", newline="") as f:
            filas = list(csv.DictReader(f))
        self.assertEqual({r["id"] for r in filas}, {e["id"] for e in self.proyecto["versiones"]["V01"]})

    def test_concreto_referencia_independiente(self):
        # 80*(.4*.4*2.8); sumatoria manual de luces 579.6m*.3*.4;
        # 4*(360-17.2)*.2. En V02 luces totales 573.8m.
        esperados = {
            "V01": ("35.840", "69.552", "274.240", "181251.68"),
            "V02": ("44.550", "60.249", "342.800", "213358.51")}
        for v, (cols, vigas, losas, costo) in esperados.items():
            p = self.resultado["presupuestos"][v]
            indice = {f["partida"]: f for f in p["partidas"]}
            for c, esperado in zip(("EST-003", "EST-004", "EST-005"), (cols, vigas, losas)):
                self.assertLessEqual(abs(indice[c]["cantidad"] - D(esperado)), D(".000001"))
            self.assertEqual(sum(indice[c]["importe"] for c in ("EST-003", "EST-004", "EST-005")), D(costo))

    def test_muro_vanos_y_acabados(self):
        for v, esperado in (("V01", D("9.31")), ("V02", D("8.41"))):
            filas = [f for f in self.resultado["presupuestos"][v]["filas"] if f["elemento"] == "N1-D01-M01"]
            self.assertEqual(len(filas), 5)
            for f in filas:
                self.assertEqual(f["cantidad"], esperado)
                self.assertEqual(len(f["relacionados"]), 2)
                self.assertIn("/versiones/", f["fuente"]["clave"])

    def test_encofrado_y_acero_referencia(self):
        p = {f["partida"]: f for f in self.resultado["presupuestos"]["V01"]["partidas"]}
        self.assertEqual(p["EST-007"]["cantidad"], D("358.4"))  # 80*1.6*2.8
        self.assertEqual(p["EST-008"]["cantidad"], D("637.56"))  # 579.6*1.1
        self.assertEqual(p["EST-009"]["cantidad"], D("1184.52"))  # 1371.2-173.88-12.8
        self.assertEqual(p["EST-006"]["cantidad"], D("38719.68"))

    def test_auditoria_y_controles(self):
        rs = self.resultado["auditoria"]["registros"]
        self.assertEqual([h["tipo"] for h in rs[1]["hallazgos"]], ["duplicidad"])
        self.assertEqual([h["tipo"] for h in rs[2]["hallazgos"]], ["partida_faltante"])
        self.assertEqual([h["tipo"] for h in rs[3]["hallazgos"]], ["unidad"])
        self.assertEqual([h["tipo"] for h in rs[4]["hallazgos"]], ["precio"])
        self.assertEqual([h["tipo"] for h in rs[5]["hallazgos"]], ["aritmetica"])
        self.assertTrue(all(not r["hallazgos"] for r in rs[6:]))

    def test_comparacion_reconciliacion_y_reclasificacion(self):
        c = self.resultado["comparacion"]
        self.assertTrue(c["reconciliado"])
        self.assertEqual(sum(c["efectos"].values()), c["delta_cd"])
        self.assertEqual(c["efectos"]["reclasificacion"], D(16 * 20 * (125 - 85)))
        self.assertEqual(c["efectos"]["precio"], D("31243.00"))  # 44632.86*.7 redondeado
        self.assertLessEqual(abs(c["efectos"]["redondeo"]), D(".02"))
        acabados = [f for f in c["filas"] if f["elemento"] == "N1-D01-M01"]
        self.assertEqual(len(acabados), 5)  # no colisión entre muro y cuatro acabados
        self.assertEqual(sum(f["delta"] for f in acabados), D("-.9") * (95 + 38 + 45 + 18 + 24))

    def test_apu_y_economia(self):
        self.assertEqual([a["calculado"] for a in self.resultado["apu"]], [D(95), D(85), D(125)])
        for p in self.resultado["presupuestos"].values():
            e = p["economia"]
            self.assertEqual(e["gg"], moneda(e["cd"] * D(".10")))
            self.assertEqual(e["utilidad"], moneda(e["cd"] * D(".08")))
            self.assertEqual(e["total"], e["subtotal"] + e["igv"])

    def test_numeros_invalidos(self):
        for x in (None, True, "NaN", "Infinity", -1):
            with self.assertRaises(ValueError):
                numero(x)

    def test_datos_invalidos_no_desaparecen(self):
        p = deepcopy(self.proyecto)
        p["versiones"]["V01"][0]["altura_m"] = None
        r = presupuestar(p, "V01")
        self.assertFalse(r["completo"])
        self.assertIn("C-N1-A1", {b["elemento"] for b in r["bloqueos"]})
        p = deepcopy(self.proyecto)
        p["versiones"]["V01"].append(p["versiones"]["V01"][0])
        with self.assertRaises(ValueError):
            presupuestar(p, "V01")

    def test_familia_desconocida_y_anfitrion_huerfano(self):
        p = deepcopy(self.proyecto)
        p["versiones"]["V01"][0]["mediciones"] = []
        e = next(e for e in p["versiones"]["V01"] if e["familia"] == "Ventana")
        e["id_anfitrion"] = "no-existe"
        r = presupuestar(p, "V01")
        self.assertGreaterEqual(len(r["bloqueos"]), 2)

    def test_parametros_variables_y_sin_mutar(self):
        p = deepcopy(self.proyecto)
        p["economia"]["gastos_generales_pct_cd"] = 12
        r = presupuestar(p, "V01")
        self.assertEqual(r["economia"]["gg"], moneda(r["economia"]["cd"] * D(".12")))
        self.assertEqual(self.proyecto["economia"]["gastos_generales_pct_cd"], 10)

    def test_conflicto_entre_fuentes_bloquea(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in DIRECTORIO.iterdir():
                shutil.copy2(f, tmp)
            csv_archivo = Path(tmp) / "04_Elementos_BIM.csv"
            texto = csv_archivo.read_text(encoding="utf-8")
            csv_archivo.write_text(texto.replace("C-N1-A1,", "ID-ALTERADO,", 1), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Conflicto entre fuentes"):
                cargar(tmp)


class PersistenciaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resultado = procesar_desafio()

    def test_publicacion_idempotente_e_integridad(self):
        with tempfile.TemporaryDirectory() as t:
            repo = ArchivoProyecto(t)
            self.assertIsNone(repo.ultima())
            p = repo.publicar(self.resultado, "ana")
            self.assertEqual(repo.publicar(self.resultado, "ana")["hash"], p["hash"])
            repo.decidir(3, "confirmar", "Revisado duplicado", "ana")
            nuevo = repo.publicar(self.resultado, "ana")
            self.assertEqual(nuevo["n"], 2)
            self.assertEqual(repo.ultima()["hash"], nuevo["hash"])
            self.assertEqual(repo.leer()["publicaciones"][0]["decisiones"], [])
            estado = repo.leer()
            estado["publicaciones"][0]["autor"] = "alterado"
            repo._guardar(estado)
            with self.assertRaises(ValueError):
                repo.ultima()

    def test_decisiones_concurrentes_y_reintento(self):
        with tempfile.TemporaryDirectory() as t:
            repo = ArchivoProyecto(t)
            with ThreadPoolExecutor(max_workers=4) as ex:
                list(ex.map(lambda _: repo.decidir(3, "confirmar", "Mismo motivo", "ana"), range(8)))
            self.assertEqual(len(repo.leer()["decisiones"]), 1)

    def test_publicacion_bloqueada_y_ensayo(self):
        with tempfile.TemporaryDirectory() as t:
            repo = ArchivoProyecto(t)
            r = deepcopy(self.resultado)
            r["presupuestos"]["V01"]["completo"] = False
            with self.assertRaises(ValueError):
                repo.publicar(r, "ana")
            with self.assertRaises(ValueError):
                repo.ensayo({"alcance": "otra-tarea"}, "ana")
            e = repo.ensayo({"alcance": "auditoria-9-registros-v01", "manual_segundos": 200,
                            "asistido_segundos": 100, "procedimiento": "Mismo alcance, revisión incluida"}, "ana")
            self.assertIn("declarada", e["naturaleza"])


class PanelComunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from nexo.integraciones.desafio_3.panel import modelos
        cls.modelos = {m.version: m for m in modelos()}

    def test_mismo_contrato_y_alias_estables(self):
        a, b = self.modelos["V01"], self.modelos["V02"]
        self.assertEqual(a.alias, b.alias)
        for m in (a, b):
            d = m.instantanea["datos"]
            self.assertEqual(len(d["elementos"]), 520)
            self.assertEqual(len(m.instantanea["geo"]["elementos"]), 200)
            self.assertEqual({e["id_original"] for e in d["elementos"]}, set(m.alias))
            self.assertTrue(all(e["registro"] == "" for e in d["elementos"]))
            self.assertFalse(m.cronograma["disponible"])
            self.assertEqual(d["pie"], {"gg": .1, "ut": .08, "igv": .18})

    def test_volumen_geometria_coincide_con_reglas_y_huecos(self):
        def volumen(v):
            total = 0
            for i in range(0, len(v), 9):
                a, b, c = v[i:i+3], v[i+3:i+6], v[i+6:i+9]
                cruz = (b[1]*c[2]-b[2]*c[1], b[2]*c[0]-b[0]*c[2], b[0]*c[1]-b[1]*c[0])
                total += sum(x*y for x,y in zip(a, cruz)) / 6
            return abs(total)
        for m in self.modelos.values():
            geometria = {e["id_original"]: e for e in m.instantanea["geo"]["elementos"]}
            for fila in m.resultado["presupuestos"][m.version]["filas"]:
                if fila["regla"].startswith("volumen_"):
                    self.assertAlmostEqual(volumen(geometria[fila["elemento"]]["v"]), float(fila["cantidad"]), places=6)

    def test_estado_separado_y_registro_nativo(self):
        from unittest.mock import patch
        from nexo.modulos.proyectos.infraestructura import repositorio_archivos as datos
        from nexo.modulos.avances.dominio.reglas import aplicar
        with tempfile.TemporaryDirectory() as t, patch.object(datos, "ESTADO", Path(t)):
            m = self.modelos["V01"]
            self.assertEqual(m.estado, Path(t)/"desafio-3")
            registro, respuesta = aplicar({"elementos": {}, "global": ""},
                {"fecha":"2026-11-28", "registros":[{"id":m.alias["C-N1-A1"], "item":"EST-003", "cantidad":.1}]},
                m.partidas, m.elementos)
            self.assertEqual(len(respuesta["aplicados"]), 1)
            self.assertIn(str(m.alias["C-N1-A1"]), registro["elementos"])

    def test_cotizacion_por_el_mismo_puerto(self):
        from nexo.integraciones.desafio_3.catalogo_panel import CatalogoDesafio
        from nexo.modulos.presupuestos.dominio.objetos_valor import Cotizacion
        from nexo.modulos.presupuestos.dominio.reglas import cotizar
        cat = CatalogoDesafio(self.modelos["V01"])
        base = cat.leer("actual")
        self.assertEqual(cat.leer("V02")["fuente"]["version"], "V02")
        self.assertTrue(all(r["und"] not in ("hh", "% MO") for r in base["recursos"].values()))
        self.assertFalse(any("cemento" in r["desc"].lower() for r in base["recursos"].values()))
        cotizacion = Cotizacion("ARQ-001-R03", D("1.20"), "und.", "Cotización documentada",
                                "2026-11-28", False, D(".18"), alcance="Mismo ladrillo, entrega y flete")
        r = cotizar(base, cotizacion)
        self.assertTrue(r["reconciliado"])
        self.assertEqual(r["cambios_apu"][0]["pu_nuevo"], "99.00")
        self.assertEqual(D(next(p["pu"] for p in base["partidas"] if p["item"] == "ARQ-001")), D(95))


if __name__ == "__main__":
    unittest.main()
