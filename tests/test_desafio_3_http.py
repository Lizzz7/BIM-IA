"""Contrato HTTP y separación de roles con estado temporal; sin APIs de IA externas."""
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
from nexo.api.desafio import asistir
from nexo.bootstrap import procesar_desafio
from nexo.modulos.proyectos.infraestructura import repositorio_archivos as D


class HttpDesafioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporal = tempfile.TemporaryDirectory()
        cls.parches = [patch.dict("os.environ", {"NEXO_ESTADO_DESAFIO": cls.temporal.name}),
                       patch.object(D, "ESTADO", Path(cls.temporal.name) / "registros"),
                       patch.object(http, "INGENIEROS", {"prueba": "ana"}),
                       patch.object(http, "TOKEN", ""), patch.object(http, "SOLO_LECTURA", False)]
        for p in cls.parches:
            p.start()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), http.Manejador)
        cls.hilo = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.hilo.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.hilo.join()
        for p in reversed(cls.parches):
            p.stop()
        cls.temporal.cleanup()

    def pedir(self, ruta="", datos=None, ingeniero=False, estado=200, cookie=None, cabeceras=None):
        c = cliente_http.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        cab = {"Content-Type": "application/json"}
        if ingeniero:
            cab["Cookie"] = "nexo_token=prueba"
        if cookie:
            cab["Cookie"] = cookie
        cab.update(cabeceras or {})
        c.request("GET" if datos is None else "POST", "/api/proyectos/desafio-3"+ruta,
                  None if datos is None else json.dumps(datos), cab)
        r = c.getresponse()
        contenido = r.read()
        c.close()
        self.assertEqual(r.status, estado, contenido[:500])
        return json.loads(contenido)

    def test_flujo_ingeniero_cliente(self):
        # Sin publicación, no se filtra el borrador.
        lector = self.pedir()
        self.assertIsNone(lector["resultado"])
        self.assertFalse(lector["puede_editar"])
        self.pedir("/publicar", {}, estado=403)
        ingeniero = self.pedir(ingeniero=True)
        self.assertEqual(ingeniero["resultado"]["presupuestos"]["V01"]["elementos"], 520)
        self.pedir("/decisiones", {"fila": 3, "decision": "confirmar", "motivo": "Coincidencia revisada"},
                   ingeniero=True)
        pub = self.pedir("/publicar", {}, ingeniero=True)
        otra = self.pedir("/publicar", {}, ingeniero=True)
        self.assertEqual(pub["resultado"]["hash"], otra["resultado"]["hash"])
        lector = self.pedir()
        self.assertTrue(lector["publicado"])
        self.assertEqual(len(lector["decisiones"]), 1)
        # Una decisión nueva no cambia una fotografía ya publicada.
        self.pedir("/decisiones", {"fila": 4, "decision": "consultar", "motivo": "Revisar asignación"},
                   ingeniero=True)
        self.assertEqual(len(self.pedir()["decisiones"]), 1)
        self.pedir("/decisiones", {"fila": 4, "decision": "consultar", "motivo": "x"}, estado=403)
        self.pedir("/publicar", {}, estado=403, cookie="nexo_token=prueba; nexo_vista=compartida")

    def test_solicitudes_invalidas(self):
        self.pedir("/decisiones", {"fila": 100, "decision": "confirmar", "motivo": "x"}, ingeniero=True, estado=400)
        self.pedir("/otra/publicar", {}, ingeniero=True, estado=404)
        self.pedir("/asistente", {"elemento": "NO-EXISTE"}, ingeniero=True, estado=404)
        self.pedir("/publicar", {}, ingeniero=True, estado=403,
                   cabeceras={"Origin": "https://sitio-ajeno.invalid"})
        self.pedir("/publicar", {}, ingeniero=True, estado=400,
                   cabeceras={"Content-Type": "text/plain"})

    def test_mismo_panel_y_rutas_comunes_sin_filtrar_borrador(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"NEXO_ESTADO_DESAFIO":tmp}):
            def peticion(ruta, ingeniero=False):
                c = cliente_http.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
                cookie = "nexo_modelo=desafio-3; nexo_version=V01" + ("; nexo_token=prueba" if ingeniero else "")
                c.request("GET", ruta, headers={"Cookie":cookie})
                respuesta = c.getresponse()
                data = respuesta.read()
                c.close()
                self.assertEqual(respuesta.status, 200)
                return data
            lector = json.loads(peticion("/api/datos"))
            self.assertEqual(lector["elementos"], [])
            self.assertEqual(json.loads(peticion("/api/geometria"))["elementos"], [])
            html = peticion("/", True).decode()
            self.assertIn('id="rail"', html)
            self.assertIn('id="pag-visor"', html)
            self.assertIn('const CRONO = null;', html)
            self.assertIn("/ia/proyecto_desafio.js", html)
            self.assertNotIn("/desafio/app.js", html)
            datos = json.loads(peticion("/api/datos", True))
            self.assertEqual(len(datos["elementos"]), 520)
            self.assertEqual(len(json.loads(peticion("/api/geometria", True))["elementos"]), 200)
            self.assertEqual(datos["nexo"]["modelo"], "desafio-3")
            self.pedir("/publicar", {}, ingeniero=True)
            self.assertEqual(len(json.loads(peticion("/api/datos"))["elementos"]), 520)

    def test_ia_sin_modelo_y_salida_no_validada(self):
        from nexo.integraciones.ia import llm
        r = procesar_desafio()
        with patch.object(llm, "disponible", return_value=False):
            salida = asistir(r, {"elemento": "N1-D01-M01"})
            self.assertEqual(salida["modo"], "reglas")
        with patch.object(llm, "disponible", return_value=True), patch.object(
            llm, "pedir_json", return_value=({"texto": "No validado"}, {"aceptado": False})
        ):
            self.assertEqual(asistir(r, {"elemento": "N1-D01-M01"})["modo"], "abstencion")


if __name__ == "__main__":
    unittest.main()
