"""Importación neutral, sin modelos del repositorio, sin red ni base de datos."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import nexo
from nexo import bootstrap
from nexo.modulos.proyectos.infraestructura import repositorio_archivos as D
from nexo.modulos.importaciones.dominio.formato import normalizar
from nexo.modulos.importaciones.infraestructura.archivos import RepositorioImportaciones

CSV = b"codigo,descripcion,unidad,cantidad,precio_unitario\n01.01,Excavacion,m3,100,25.50\n"


class ImportacionesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self.tmp.name)
        self.parches = [patch.object(D, "MODELOS", self.raiz / "modelos"),
                        patch.object(D, "ESTADO", self.raiz / "estado"),
                        patch.object(D, "REPO", self.raiz / "repo")]
        for p in self.parches:
            p.start()
        self.addCleanup(self.tmp.cleanup)
        for p in self.parches:
            self.addCleanup(p.stop)
        self.servicio = bootstrap.importaciones()
        self.proyecto = self.servicio.repo.crear("Obra A")

    def preview(self, contenido=CSV, nombre="obra.csv", proyecto=None, **op):
        return self.servicio.previsualizar(proyecto or self.proyecto["id"],
            [{"nombre": nombre, "contenido": contenido, **op}], "2026-11-01")

    def confirmar(self, vista, proyecto=None):
        self.assertTrue(vista["confirmable"], vista)
        return self.servicio.confirmar(proyecto or self.proyecto["id"], vista["importacion_id"])

    def test_csv_sin_repo_vista_previa_y_reinicio(self):
        self.assertEqual(D.listar(), [])
        with self.assertRaisesRegex(ValueError, "repetido"):
            self.servicio.previsualizar(self.proyecto["id"], [
                {"nombre":"obra.csv","contenido":CSV}, {"nombre":"OBRA.CSV","contenido":CSV}], "2026-11-01")
        vista = self.preview()
        self.assertEqual(D.listar(), [])  # la vista previa no publica
        r = self.confirmar(vista)
        self.assertEqual(len(D.listar()), 1)
        m = D.obtener(self.proyecto["id"])
        self.assertEqual(m.partidas["01.01"]["pu"], 25.5)
        self.assertEqual(m.instantanea["geo"]["elementos"], [])
        self.assertFalse(m.instantanea["datos"]["capacidades"]["cronograma"])
        self.assertEqual(m.F["normalizado"].parent.joinpath("originales/obra.csv").read_bytes(), CSV)
        repo_nuevo = RepositorioImportaciones(D.MODELOS)
        self.assertEqual(repo_nuevo.proyecto(m.id)["nombre"], "Obra A")
        D._reg["firma"] = None
        self.assertEqual(D.obtener(m.id).partidas, m.partidas)
        self.assertEqual(self.confirmar(vista)["version"], r["version"])

    def test_dos_proyectos_aislados_y_reintento_concurrente(self):
        b = self.servicio.repo.crear("Obra B")
        vista = self.preview()
        with ThreadPoolExecutor(max_workers=4) as pool:
            resultados = list(pool.map(lambda _: self.confirmar(vista), range(4)))
        self.assertEqual({r["version"] for r in resultados}, {"V0001"})
        self.assertEqual(sum(not r["reintento"] for r in resultados), 1)
        with self.assertRaises(LookupError):
            self.servicio.confirmar(b["id"], vista["importacion_id"])
        self.confirmar(self.preview(CSV.replace(b"25.50", b"30.00"), proyecto=b["id"]), b["id"])
        D.usar(self.proyecto["id"])
        from nexo_ia.metrado import registrar
        r = registrar({"fecha":"2026-11-02","request_id":"r1","registros":[{"id":0,"item":"01.01","cantidad":5}]})
        self.assertTrue(r["guardado"])
        D.usar(b["id"])
        self.assertEqual(D.leer_registros()["global"], "")
        self.assertEqual(D.partidas()["01.01"]["pu"], 30)
        D.usar(self.proyecto["id"])
        self.assertIn("|5.0;", D.leer_registros()["global"])

    def test_duplicados_y_archivos_invalidos_no_publican(self):
        for contenido, nombre in [
            (CSV + b"01.01,Duplicada,m3,1,2\n", "obra.csv"),
            (CSV.replace(b"25.50", b"NaN"), "obra.csv"),
            (CSV.replace(b"100", b"-1"), "obra.csv"),
            (b'{"partidas":[],"partidas":[]}', "obra.json"),
            (b'{"esquema":"nexo-proyecto/999"}', "obra.json"),
            (b'{"partidas":[true]}', "obra.json"),
            (b'{"partidas":{},"elementos":[]}', "obra.json"),
        ]:
            with self.subTest(nombre=nombre, contenido=contenido):
                r = self.preview(contenido, nombre)
                self.assertFalse(r["confirmable"])
                self.assertNotIn("importacion_id", r)
        self.assertEqual(D.listar(), [])

    def test_mapeo_manual_y_decimal_coma(self):
        datos = "Clave;Detalle;Medida;Q;Costo\nA-1;Piso;m2;12,5;20,10\n".encode()
        r = self.preview(datos)
        self.assertFalse(r["confirmable"])
        self.assertIn("Clave", r["archivos"][0]["columnas"])
        r = self.preview(datos, mapeo={"item":"Clave","desc":"Detalle","und":"Medida","metrado":"Q","pu":"Costo"})
        self.confirmar(r)
        self.assertEqual(D.obtener(self.proyecto["id"]).partidas["A-1"]["metrado"], 12.5)

    def test_json_con_vinculos_y_geometria(self):
        p = {"inicio":"2026-11-01","partidas":[{"item":"A","desc":"Muro","und":"m2","metrado":10,"pu":20}],
             "elementos":[{"id":"GUID-EXTERNO","tipo":"Muro"}],
             "vinculos":[{"elemento_id":"GUID-EXTERNO","item":"A","metrado":10}],
             "geometria":[{"id":"GUID-EXTERNO","v":[0,0,0,1,0,0,0,1,0]}]}
        self.confirmar(self.preview(json.dumps(p).encode(), "obra.json"))
        m = D.obtener(self.proyecto["id"])
        e = next(iter(m.elementos.values()))
        self.assertEqual(e["id_original"], "GUID-EXTERNO")
        self.assertEqual(m.instantanea["geo"]["elementos"][0]["id"], e["id"])
        self.assertTrue(m.instantanea["datos"]["capacidades"]["vinculos"])

    def test_versiones_idempotentes_y_proteccion_de_historial(self):
        self.confirmar(self.preview())
        self.assertTrue(self.confirmar(self.preview())["reintento"])
        D.usar(self.proyecto["id"])
        from nexo_ia.metrado import registrar
        registrar({"fecha":"2026-11-02","registros":[{"id":0,"item":"01.01","cantidad":5}]})
        invalida = self.preview(CSV.replace(b",m3,", b",kg,"))
        with self.assertRaisesRegex(ValueError, "unidad"):
            self.confirmar(invalida)
        r = self.confirmar(self.preview(CSV.replace(b"25.50", b"30")))
        self.assertEqual(r["version"], "V0002")
        self.assertEqual(D.obtener(self.proyecto["id"], "V0001").partidas["01.01"]["pu"], 25.5)
        D.usar(self.proyecto["id"])
        self.assertIn("|5.0;", D.leer_registros()["global"])

    def test_validacion_de_referencias_y_numeros(self):
        p = [{"item":"A","desc":"A","und":"m3","metrado":1,"pu":2}]
        for cantidad in (True, "NaN", "Infinity", -1, None):
            with self.assertRaises(ValueError):
                normalizar([{**p[0],"pu":cantidad}], [], [], [])
        with self.assertRaisesRegex(ValueError, "inexistente"):
            normalizar(p, [{"id":"e"}], [{"elemento_id":"e","item":"B","metrado":1}], [])
        with self.assertRaises(ValueError):
            self.servicio.repo.proyecto("../otro")
        with self.assertRaises(ValueError):
            self.servicio.confirmar(self.proyecto["id"], "../otra")

    def test_ifc_real_generado_y_csv_sin_vinculos_inventados(self):
        try:
            import ifcopenshell
            import ifcopenshell.api
        except ImportError:
            self.skipTest("ifcopenshell no instalado")
        f = ifcopenshell.api.run("project.create_file", version="IFC4")
        proyecto = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcProject", name="Proyecto IFC")
        ifcopenshell.api.run("unit.assign_unit", f)
        contexto = ifcopenshell.api.run("context.add_context", f, context_type="Model")
        cuerpo = ifcopenshell.api.run("context.add_context", f, context_type="Model", context_identifier="Body",
                                     target_view="MODEL_VIEW", parent=contexto)
        muro = ifcopenshell.api.run("root.create_entity", f, ifc_class="IfcWall", name="Muro independiente")
        representacion = ifcopenshell.api.run("geometry.add_wall_representation", f, context=cuerpo,
                                              length=2, height=3, thickness=.2)
        ifcopenshell.api.run("geometry.assign_representation", f, product=muro, representation=representacion)
        ifcopenshell.api.run("geometry.edit_object_placement", f, product=muro)
        originales = [{"nombre":"proyecto.ifc","contenido":f.to_string().encode()},
                      {"nombre":"presupuesto.csv","contenido":CSV}]
        r = self.servicio.previsualizar(self.proyecto["id"], originales, "2026-11-01")
        self.confirmar(r)
        m = D.obtener(self.proyecto["id"])
        self.assertTrue(m.instantanea["geo"]["elementos"])
        self.assertEqual(next(iter(m.elementos.values()))["id_original"], muro.GlobalId)
        self.assertFalse(m.instantanea["datos"]["capacidades"]["vinculos"])
        self.assertTrue(any("sin partidas" in a for a in m.normal["advertencias"]))
        vinculos = {"nombre":"vinculos.csv","tipo":"vinculos",
                    "contenido":f"elemento_id,item,metrado,und\n{muro.GlobalId},01.01,100,m3\n".encode()}
        r = self.servicio.previsualizar(self.proyecto["id"], originales + [vinculos], "2026-11-01")
        self.confirmar(r)
        m = D.obtener(self.proyecto["id"])
        self.assertEqual(next(iter(m.elementos.values()))["partidas"][0]["metrado"], 100)
        self.assertTrue(m.instantanea["datos"]["capacidades"]["vinculos"])


if __name__ == "__main__":
    unittest.main()
