"""Precios unitarios vigentes: cotización → aprobación → dashboard (/api/datos), costos y Revit (parametros_revit)."""
import http.client as cliente_http
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import zipfile
from unittest.mock import patch
from http.server import ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nexo  # noqa: E402,F401
from nexo.api import http  # noqa: E402
from nexo.integraciones.revit import puente  # noqa: E402
from nexo_ia import costos  # noqa: E402
from nexo_ia import datos as D  # noqa: E402

ING = {"Cookie": "nexo_token=k1"}


class PreciosRevitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.parches = [patch.object(D, "ESTADO", Path(cls.tmp.name) / "estado"), patch.object(http, "INGENIEROS", {"k1": "luis"}),
                       patch.object(http, "TOKEN", ""), patch.object(http, "SOLO_LECTURA", False)]
        for p in cls.parches:
            p.start()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), http.Manejador)
        cls.server.daemon_threads = True
        cls.hilo = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.hilo.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.hilo.join()
        for p in cls.parches:
            p.stop()
        cls.tmp.cleanup()

    def crudo(self, ruta, cuerpo=None, cab=None):
        c = cliente_http.HTTPConnection("127.0.0.1", self.server.server_port, timeout=120)
        try:
            c.request("GET" if cuerpo is None else "POST", ruta, None if cuerpo is None else json.dumps(cuerpo),
                      {"Content-Type": "application/json", **(cab or {})})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def pide(self, ruta, cuerpo=None, cab=None, codigo=200):
        st, b = self.crudo(ruta, cuerpo, cab)
        self.assertEqual(st, codigo, b[:300])
        return json.loads(b)

    def test_0_sin_aprobaciones_revit_recibe_el_mismo_archivo(self):
        D.usar(None)
        d, info = puente.parametros_revit()
        self.assertEqual(info["partidas_cambiadas"], 0)
        self.assertEqual(d, json.loads(D.actual().F["parametros"].read_text(encoding="utf-8")))

    def test_cotizacion_aprobada_llega_al_dashboard_costos_y_revit(self):
        cot = {"version": "actual", "codigo": "0203020003", "precio": "4", "unidad": "kg", "fuente": "Oferta de prueba",
               "fecha": "2026-11-28", "incluye_igv": False, "tasa_igv": "0.18", "alcance": "Mismo acero, entregado en obra."}
        guardada = self.pide("/api/presupuestos/cotizar/confirmar", cot, ING)
        r = self.pide("/api/precios")
        self.assertEqual(r["vigente"]["n"], 0)
        rev = next(x for x in r["revisiones"] if x["id"] == guardada["id"])
        self.assertFalse(rev["aprobada"])
        D.usar(None)
        bac0, base = costos.bac(), dict(D.actual().partidas)

        self.pide("/api/avance/compartir", {"nota": "antes de aprobar"}, ING)               # versión de avance con precios v0
        self.pide("/api/precios/aprobar", {"revision": guardada["id"]}, codigo=403)          # un lector no aprueba
        a = self.pide("/api/precios/aprobar", {"revision": guardada["id"], "nota": "acero"}, ING)
        self.assertEqual((a["n"], a["autor"]), (1, "luis"))
        self.pide("/api/precios/aprobar", {"revision": guardada["id"]}, ING, codigo=409)     # no se aprueba dos veces
        it = a["cambios"][0]["item"]
        nuevo = a["cambios"][0]["pu_nuevo"]

        # dashboard: /api/datos trae el P.U. vigente (y el de contrato)
        p = next(x for x in self.pide("/api/datos", cab=ING)["partidas"] if x["item"] == it)
        self.assertEqual((p["pu"], p["pu_contrato"]), (nuevo, base[it]["pu"]))
        # costos: el presupuesto cambia exactamente lo que dice la aprobación
        D.usar(None)
        self.assertAlmostEqual(costos.bac() - bac0, a["delta_cd_presupuesto"], delta=0.02 * len(a["cambios"]))
        self.assertAlmostEqual(self.pide("/api/ia/costos", cab=ING)["presupuesto"]["cd"], costos.bac(), places=2)

        # Revit: parametros_revit con el P.U. nuevo y VZ_Monto_Contractual movido por metrado × ΔP.U.
        st, z = self.crudo("/api/revit/paquete.zip", cab=ING)
        self.assertEqual(st, 200)
        zz = zipfile.ZipFile(io.BytesIO(z))
        d = json.loads(zz.read(f"parametros_revit_{D.actual().F['parametros'].stem.split('parametros_revit_')[1]}.json"))
        orig = json.loads(D.actual().F["parametros"].read_text(encoding="utf-8"))
        self.assertEqual(next(x for x in d["partidas"] if x["item"] == it)["pu"], nuevo)
        tot = lambda dd: sum(e["monto_concreto"] + e["monto_encofrado"] + e["monto_acero"] for e in dd["elementos"])  # noqa: E731
        esperado = sum(pp["metrado"] * (c["pu_nuevo"] - c["pu_antes"]) for c in a["cambios"]
                       for e in orig["elementos"] for pp in e["partidas"] if pp["item"] == c["item"])
        self.assertAlmostEqual(tot(d) - tot(orig), esperado, delta=0.01 * len(orig["elementos"]))
        self.assertIn("aplicar.json", zz.namelist())

        # compartir: la versión nueva dice que cambiaron los precios; la anterior conserva los suyos
        v = self.pide("/api/avance/compartir", {"nota": "con precios v1"}, ING)
        self.assertEqual(v["cambios"]["precios"], {"antes": 0, "despues": 1, "partidas": sorted(c["item"] for c in a["cambios"])})
        lector = next(x for x in self.pide("/api/datos")["partidas"] if x["item"] == it)       # el lector ve la v2 → P.U. nuevo
        self.assertEqual(lector["pu"], nuevo)
        enlace_v1 = self.pide("/api/avance/versiones")["versiones"][-1]["enlace"]
        en_v1 = next(x for x in self.pide("/api/datos", cab={"Cookie": f"nexo_vista={enlace_v1}"})["partidas"] if x["item"] == it)
        self.assertEqual(en_v1["pu"], base[it]["pu"])

    def test_importar_avance_de_revit_y_huerfanos(self):
        D.usar(None)
        reg = json.loads(D.actual().F["registros_iniciales"].read_text(encoding="utf-8"))
        uno = next(iter(D.elementos()))
        reg["elementos"][str(uno)] = {"registro": "2027-06-30|" + D.elementos()[uno]["partidas"][0]["item"] + "|0.5;", "obs": ""}
        reg["elementos"]["999999999"] = {"registro": "2027-06-30|04.04.01|1;", "obs": ""}
        vista = self.pide("/api/revit/importar-avance", {"registros": reg}, ING)
        self.assertFalse(vista["aplicado"])
        self.assertTrue(vista["cambios"]["hay_cambios"])
        self.assertEqual(vista["elementos_fuera_del_modelo"], [999999999])
        self.pide("/api/revit/importar-avance", {"registros": reg, "aplicar": True}, codigo=403)
        self.assertTrue(self.pide("/api/revit/importar-avance", {"registros": reg, "aplicar": True}, ING)["aplicado"])
        h = self.pide("/api/revit/resumen", cab=ING)
        self.assertEqual([x["id"] for x in h["huerfanos"]], [999999999])
        self.pide("/api/revit/importar-avance", {"registros": {"x": 1}}, ING, codigo=400)


if __name__ == "__main__":
    unittest.main()
