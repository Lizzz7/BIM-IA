"""Contrato HTTP real: permisos, límites, confirmación e integración con el panel."""
import base64
import http.client as cliente_http
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import nexo
from nexo.api import http
from nexo.modulos.proyectos.infraestructura import repositorio_archivos as D

CSV = b"item,desc,und,metrado,pu\nA-1,Excavacion,m3,100,25.50\n"


class ImportacionesHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        self.parches = [patch.object(D, "MODELOS", raiz/"modelos"), patch.object(D, "ESTADO", raiz/"estado"),
                        patch.object(D, "REPO", raiz/"repo"), patch.object(http, "INGENIEROS", {"prueba":"ana"}),
                        patch.object(http, "TOKEN", ""), patch.object(http, "SOLO_LECTURA", False)]
        for p in self.parches:
            p.start()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), http.Manejador)
        self.server.daemon_threads = True
        self.hilo = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.hilo.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.hilo.join()
        for p in reversed(self.parches):
            p.stop()
        self.tmp.cleanup()

    def pedir(self, ruta, datos=None, ingeniero=True, estado=200, cabeceras=None):
        c = cliente_http.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        h = {"Content-Type":"application/json"}
        if ingeniero:
            h["X-Nexo-Token"] = "prueba"
        h.update(cabeceras or {})
        c.request("GET" if datos is None else "POST", ruta, None if datos is None else json.dumps(datos), h)
        r = c.getresponse()
        contenido = r.read()
        c.close()
        self.assertEqual(r.status, estado, contenido[:1000])
        return contenido.decode() if "text/html" in r.getheader("Content-Type","") else json.loads(contenido)

    def cargar(self, contenido=CSV, nombre="a.csv"):
        p = self.pedir("/api/importaciones/proyectos", {"nombre":"Proyecto de prueba"})["proyecto"]
        r = self.pedir("/api/importaciones/previsualizar", {
            "proyecto_id":p["id"], "inicio":"2026-11-01",
            "archivos":[{"nombre":nombre,"base64":base64.b64encode(contenido).decode()}]})
        self.assertTrue(r["confirmable"], r)
        m = self.pedir("/api/importaciones/confirmar", {"proyecto_id":p["id"],"importacion_id":r["importacion_id"]})["proyecto"]
        return m

    def test_flujo_sin_obra_inicial_y_panel_comun(self):
        self.assertIn("/ia/importaciones.js", self.pedir("/"))
        m = self.cargar()
        q = "?modelo="+m["id"]
        html = self.pedir("/"+q)
        self.assertIn('id="pag-visor"', html)
        self.assertIn("const CRONO = null;", html)
        self.assertIn("window.NEXO_PROYECTO_IMPORTADO=true", html)
        self.assertIn("/ia/importaciones.js", html)
        d = self.pedir("/api/datos"+q)
        self.assertEqual(d["nexo"]["modelo"], m["id"])
        self.assertEqual(d["partidas"][0]["pu"], 25.5)
        self.assertEqual(self.pedir("/api/geometria"+q)["elementos"], [])
        reg = self.pedir("/api/metrado"+q, {"fecha":"2026-11-02","request_id":"r1","registros":[{"id":0,"item":"A-1","cantidad":110}]})
        self.assertTrue(reg["guardado"])
        self.assertEqual(len(self.pedir("/api/ia/auditoria"+q)["hallazgos"]), 1)
        costos = self.pedir("/api/ia/costos"+q)
        self.assertEqual(costos["presupuesto"]["cd"], 2550)
        self.assertIsNone(costos["spi"])
        self.assertEqual(self.pedir("/api/presupuestos"+q)["versiones"][0]["id"], "actual")
        self.assertTrue(self.pedir("/api/presupuestos/comparar"+q+"&a=actual&b=modelo:V0001")["reconciliado"])
        self.pedir("/api/ia/estado"+q)

    def test_arranque_y_acceso_sin_proyectos(self):
        with patch.object(http, "ThreadingHTTPServer") as servidor, patch("builtins.print"):
            servidor.return_value.serve_forever.side_effect = KeyboardInterrupt
            http.main()
            servidor.return_value.serve_forever.assert_called_once()
        c = cliente_http.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        c.request("GET", "/entrar?token=prueba")
        r = c.getresponse()
        r.read()
        self.assertEqual(r.status, 302)
        self.assertIn("nexo_token=prueba", r.getheader("Set-Cookie"))
        c.close()

    def test_permisos_origen_tipo_y_rutas(self):
        self.assertFalse(self.pedir("/api/importaciones/proyectos", ingeniero=False)["puede_importar"])
        self.pedir("/api/importaciones/proyectos", {"nombre":"x"}, ingeniero=False, estado=403)
        for h, estado in [({"Origin":"https://ajeno.invalid"},403),
                          ({"Sec-Fetch-Site":"cross-site"},403),
                          ({"Content-Type":"text/plain"},400),
                          ({"Cookie":"nexo_vista=compartida"},403)]:
            self.pedir("/api/importaciones/proyectos", {"nombre":"x"}, cabeceras=h, estado=estado)
        p = self.pedir("/api/importaciones/proyectos", {"nombre":"x"})["proyecto"]
        self.pedir("/api/importaciones/previsualizar", {"proyecto_id":p["id"], "archivos":[
            {"nombre":"../fuera.csv", "base64":base64.b64encode(CSV).decode()}]}, estado=400)
        self.pedir("/api/importaciones/confirmar", {"proyecto_id":p["id"],"importacion_id":"0"*32}, estado=404)
        self.pedir("/api/datos?modelo=p-inexistente", estado=404)
        self.pedir("/api/importaciones/previsualizar", {"proyecto_id":p["id"], "archivos":[
            {"nombre":"CON.csv", "base64":base64.b64encode(CSV).decode()}]}, estado=400)
        m = self.cargar()
        self.pedir("/api/datos?modelo="+m["id"]+"&version=V9999", estado=404)
        d = self.pedir("/api/datos?modelo="+m["id"], cabeceras={
            "Cookie":"nexo_modelo=p-otro-proyecto; nexo_version=V9999"})
        self.assertEqual(d["nexo"]["version"], "V0001")

    def test_lector_no_recibe_borrador_y_publicacion_conserva_version(self):
        m = self.cargar()
        q = "?modelo="+m["id"]
        self.assertEqual(self.pedir("/api/datos"+q, ingeniero=False)["partidas"], [])
        self.assertEqual(self.pedir("/api/geometria"+q, ingeniero=False)["elementos"], [])
        self.pedir("/api/ia/costos"+q, ingeniero=False, estado=403)
        self.pedir("/api/avance/compartir"+q, {"nota":"Primera publicación"})
        vista = self.pedir("/api/importaciones/previsualizar", {
            "proyecto_id":m["id"],"inicio":"2026-11-01","archivos":[
                {"nombre":"a.csv","base64":base64.b64encode(CSV.replace(b"25.50",b"30")).decode()}]})
        self.pedir("/api/importaciones/confirmar", {"proyecto_id":m["id"],"importacion_id":vista["importacion_id"]})
        self.assertEqual(self.pedir("/api/datos"+q)["partidas"][0]["pu"], 30)
        lector = self.pedir("/api/datos"+q, ingeniero=False)
        self.assertEqual(lector["partidas"][0]["pu"], 25.5)
        self.assertEqual(lector["nexo"]["version"], "V0001")
        self.pedir("/api/metrado"+q+"&version=V0001", {
            "fecha":"2026-11-02","registros":[{"id":0,"item":"A-1","cantidad":1}]}, estado=403)


if __name__ == "__main__":
    unittest.main()
