"""Versiones de avance, roles (lector / ingeniero) y enlace de «Compartir cambios», por HTTP con estado temporal."""
import http.client as cliente_http
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nexo  # noqa: E402,F401
from nexo.api import http  # noqa: E402
from nexo_ia import costos  # noqa: E402
from nexo_ia import datos as D  # noqa: E402

CLAVE = "clave-ana"
ING = {"Cookie": f"nexo_token={CLAVE}"}
CORTE = "2027-06-30"


class VersionesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.parches = [patch.object(D, "ESTADO", Path(cls.tmp.name) / "estado"), patch.object(http, "INGENIEROS", {CLAVE: "ana"}),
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
        c.request("GET" if cuerpo is None else "POST", ruta, None if cuerpo is None else json.dumps(cuerpo),
                  {"Content-Type": "application/json", **(cab or {})})
        r = c.getresponse()
        try:
            return r.status, r.getheaders(), r.read()
        finally:
            c.close()

    def pide(self, ruta, cuerpo=None, cab=None, codigo=200):
        st, _, b = self.crudo(ruta, cuerpo, cab)
        self.assertEqual(st, codigo, b[:300])
        return json.loads(b)

    def registrar(self, texto):
        p = self.pide("/api/ia/parte", {"texto": texto, "fecha": CORTE}, ING)
        self.assertTrue(p["registros"], p)
        r = self.pide("/api/metrado", {"fecha": CORTE, "registros": p["registros"]}, ING)
        self.assertTrue(r["guardado"], r)
        return r

    def test_flujo_completo(self):
        # 1. roles
        self.assertEqual(self.pide("/api/ia/estado")["rol"], "lector")
        st = self.pide("/api/ia/estado", cab=ING)
        self.assertEqual((st["rol"], st["nombre"], st["puede_escribir"]), ("ingeniero", "ana", True))
        self.pide("/api/metrado", {"fecha": CORTE, "registros": []}, codigo=403)
        self.pide("/api/avance/compartir", {"nota": "x"}, codigo=403)
        self.pide("/api/avance/pendiente", codigo=403)

        # 2. el ingeniero registra y comparte → versión 1
        self.registrar("Vaciamos las columnas del 2do piso, lado A")
        pend = self.pide("/api/avance/pendiente", cab=ING)
        self.assertTrue(pend["hay_cambios"])
        v1 = self.pide("/api/avance/compartir", {"nota": "columnas piso 2"}, ING)
        self.assertEqual((v1["n"], v1["autor"]), (1, "ana"))
        self.assertTrue(v1["enlace_url"].endswith("/v/" + v1["enlace"]))
        self.pide("/api/avance/compartir", {"nota": "otra vez"}, ING, codigo=400)        # sin cambios
        reg_v1 = json.loads((D.ESTADO / D.actual().id / "avances" / "1.json").read_text(encoding="utf-8"))["registros"]

        # 3. el borrador sigue: el lector NO lo ve, sigue viendo la versión 1
        antes = costos.ev(reg=D.leer_registros())
        r2 = self.registrar("Se vació la losa del 3er piso")
        despues = costos.ev(reg=D.leer_registros())
        datos_lector = self.pide("/api/datos")
        con_reg = {str(e["id"]): e["registro"] for e in datos_lector["elementos"] if e.get("registro")}
        self.assertEqual(con_reg, {k: n["registro"] for k, n in reg_v1["elementos"].items() if n.get("registro")})
        self.assertAlmostEqual(self.pide(f"/api/ia/costos?corte={CORTE}")["valorizado"],
                               costos.r2(costos.ev(hasta=CORTE, reg=reg_v1)), places=2)
        self.assertGreater(self.pide(f"/api/ia/costos?corte={CORTE}", cab=ING)["valorizado"],
                           self.pide(f"/api/ia/costos?corte={CORTE}")["valorizado"])

        # 4. el enlace: deja la cookie de vista; con ella, aun siendo ingeniero, es solo lectura
        st_, cab, _ = self.crudo("/v/" + v1["enlace"])
        self.assertEqual(st_, 302)
        self.assertTrue(any(k.lower() == "set-cookie" and v.startswith(f"nexo_vista={v1['enlace']}") for k, v in cab))
        vista = {"Cookie": f"nexo_token={CLAVE}; nexo_vista={v1['enlace']}"}
        e = self.pide("/api/ia/estado", cab=vista)
        self.assertEqual((e["version_vista"]["n"], e["puede_escribir"]), (1, False))
        self.pide("/api/metrado", {"fecha": CORTE, "registros": []}, vista, codigo=403)
        self.assertEqual(self.crudo("/v/no-existe")[0], 404)

        # 5. versión 2: los cambios dicen cuánto subió en S/
        v2 = self.pide("/api/avance/compartir", {"nota": "losa piso 3"}, ING)
        self.assertEqual(v2["n"], 2)
        self.assertAlmostEqual(v2["cambios"]["valorizado_cd"]["delta"], costos.r2(despues - antes), places=2)
        self.assertAlmostEqual(v2["cambios"]["valorizado_cd"]["delta"], r2["monto_cd"], places=1)
        lista = self.pide("/api/avance/versiones")
        self.assertEqual([x["n"] for x in lista["versiones"]], [2, 1])
        self.assertTrue(lista["cadena"]["integra"])
        self.assertEqual(self.pide("/api/ia/estado")["version_vista"]["n"], 2)             # el lector ya ve la 2

        # 6. Revit: registros de una versión
        self.assertEqual(self.pide("/api/registros.json?avance=1"), reg_v1)

        # 7. vuelo del dron → versión 3 con su nube; la versión 1 (antes del vuelo) no tiene nube ni escaneo
        d = self.pide("/api/ia/escaneo/demo", {"fecha": CORTE}, ING)
        v3 = self.pide("/api/avance/compartir", {"nota": "vuelo"}, ING)
        self.assertEqual(v3["cambios"]["dron"]["fecha"], CORTE)
        self.assertEqual(len(v3["cambios"]["dron"]["alertas_nuevas"]), len(d["alertas_valorizacion"]))
        self.assertEqual(self.crudo("/api/ia/escaneo/nube.bin")[0], 200)                    # lector → v3
        self.assertTrue(self.pide("/api/ia/escaneo", cab=vista).get("vacio"))                # enlace de v1
        self.assertEqual(self.crudo("/api/ia/escaneo/nube.bin", cab=vista)[0], 404)

        # 8. si alguien edita una versión a mano, la cadena lo delata
        p = D.ESTADO / D.actual().id / "avances" / "1.json"
        v = json.loads(p.read_text(encoding="utf-8"))
        v["nota"] = "editado a mano"
        p.write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
        cad = self.pide("/api/avance/versiones")["cadena"]
        self.assertFalse(cad["integra"])
        self.assertEqual(cad["problemas"][0]["n"], 1)


if __name__ == "__main__":
    unittest.main()
