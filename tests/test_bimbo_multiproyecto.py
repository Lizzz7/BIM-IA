"""La integración respeta identidad, capacidades, publicaciones y verificación del LLM."""
import base64
import http.client
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import nexo
from nexo.api import http as servidor_http
from nexo.integraciones.ia import llm
from nexo.modulos.proyectos.infraestructura import repositorio_archivos as D
from nexo.modulos.proyectos.aplicacion.panorama import resumir


class PanoramaTests(unittest.TestCase):
    def test_no_fabrica_cronograma_y_redondea_por_partida(self):
        d = {"partidas":[{"item":"A","pu":"1.005","metrado":1}],
             "elementos":[],"registroGlobal":"2026-11-01|A|1;2026-12-01|A|1;","pie":{}}
        r = resumir(d, "2026-11-28")
        self.assertEqual(r["presupuesto"]["cd"], 1.01)
        self.assertEqual(r["valorizado"], 1.01)
        self.assertIsNone(r["programado"])
        self.assertFalse(r["capacidades"]["dron"])


class BimboHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        self.parches = [
            patch.object(D, "ESTADO", raiz/"estado"), patch.object(D, "MODELOS", raiz/"modelos"),
            patch.dict("os.environ", {"NEXO_ESTADO_DESAFIO":str(raiz/"desafio")}),
            patch.object(servidor_http, "INGENIEROS", {"prueba":"ana"}),
            patch.object(servidor_http, "TOKEN", ""), patch.object(servidor_http, "SOLO_LECTURA", False),
            patch.object(llm, "disponible", return_value=False)]
        for p in self.parches:
            p.start()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), servidor_http.Manejador)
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

    def pedir(self, ruta, datos=None, ingeniero=True, codigo=200):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        cab = {"Content-Type":"application/json"}
        if ingeniero:
            cab["X-Nexo-Token"] = "prueba"
        c.request("POST" if datos is not None else "GET", ruta,
                  json.dumps(datos) if datos is not None else None, cab)
        r = c.getresponse()
        b = r.read()
        tipo = r.getheader("Content-Type", "")
        c.close()
        self.assertEqual(r.status, codigo, b[:500])
        return json.loads(b) if "application/json" in tipo else b.decode()

    def importar(self, nombre="Obra CSV", precio=25.5):
        p = self.pedir("/api/importaciones/proyectos", {"nombre":nombre})["proyecto"]
        return self.actualizar(p["id"], precio)

    def actualizar(self, proyecto_id, precio):
        csv = f"item,desc,und,metrado,pu\nA-1,Excavacion,m3,100,{precio}\n".encode()
        vista = self.pedir("/api/importaciones/previsualizar", {"proyecto_id":proyecto_id,
            "inicio":"2026-11-01","archivos":[{"nombre":"obra.csv","base64":base64.b64encode(csv).decode()}]})
        return self.pedir("/api/importaciones/confirmar", {
            "proyecto_id":proyecto_id,"importacion_id":vista["importacion_id"]})["proyecto"]

    def test_tema_asistente_y_panorama_de_obra_neutral(self):
        p = self.importar()
        q = "?modelo="+p["id"]
        html = self.pedir("/"+q)
        for recurso in ("bimbo.css","bimbo_viz.js","proyectos.js","importaciones.js","nexo_ia.js"):
            self.assertIn("/ia/"+recurso, html)
        r = self.pedir("/api/ia/panorama"+q)
        self.assertEqual(r["presupuesto"]["cd"], 2550)
        self.assertEqual(r["modelo"]["id"], p["id"])
        self.assertIsNone(r["programado"])
        self.assertFalse(r["capacidades"]["dron"])
        chat = self.pedir("/api/ia/parte"+q, {"texto":"¿Cuál es el presupuesto?"})
        self.assertEqual(chat["cifras"][0]["valor"], 2550)
        partida = self.pedir("/api/ia/parte"+q, {"texto":"¿Cuál es el saldo de A-1?"})
        self.assertEqual(partida["tema"], "partida")
        self.pedir("/api/ia/parte"+q, {"texto":"Hoy vaciamos concreto"}, codigo=400)
        self.assertEqual(self.pedir("/api/datos"+q)["registroGlobal"], "")

    def test_lector_del_importado_solo_consulta_publicacion(self):
        p = self.importar()
        q = "?modelo="+p["id"]
        pendiente = self.pedir("/api/ia/panorama"+q, ingeniero=False)
        self.assertTrue(pendiente["publicacion_pendiente"])
        self.assertEqual(pendiente["presupuesto"]["cd"], 0)
        self.assertIn("window.NEXO_SOLO_LECTURA=true", self.pedir("/"+q, ingeniero=False))
        self.pedir("/api/ia/parte"+q, {"texto":"¿Presupuesto?"}, ingeniero=False, codigo=403)
        self.pedir("/api/avance/compartir"+q, {"nota":"Publicación"})
        self.actualizar(p["id"], 30)
        lector = self.pedir("/api/ia/parte"+q, {"texto":"¿Presupuesto?"}, ingeniero=False)
        ingeniero = self.pedir("/api/ia/parte"+q, {"texto":"¿Presupuesto?"})
        self.assertEqual(lector["cifras"][0]["valor"], 2550)
        self.assertEqual(ingeniero["cifras"][0]["valor"], 3000)

    def test_desafio_publicacion_panorama_y_chat_no_filtran_avances(self):
        q = "?modelo=desafio-3&version=V01&corte=2027-03-20"
        chat = "/api/proyectos/desafio-3/consulta?version=V01"
        texto = {"texto":"¿Cuánto está valorizado?","corte":"2027-03-20"}
        self.assertTrue(self.pedir("/api/ia/panorama"+q, ingeniero=False)["publicacion_pendiente"])
        self.assertEqual(self.pedir(chat, texto, ingeniero=False)["cifras"], [])
        self.pedir("/api/proyectos/desafio-3/publicar", {})
        modelo = D.obtener("desafio-3", "V01")
        e = next(e for e in modelo.elementos.values() if e["partidas"])
        item = e["partidas"][0]["item"]
        self.pedir("/api/metrado"+q, {"fecha":"2027-03-20","registros":[{"id":e["id"],"item":item,"cantidad":.1}]})
        self.assertGreater(self.pedir("/api/ia/panorama"+q)["valorizado"], 0)
        self.assertEqual(self.pedir("/api/ia/panorama"+q, ingeniero=False)["valorizado"], 0)
        self.assertEqual(self.pedir(chat, texto, ingeniero=False)["cifras"][0]["valor"], 0)
        self.assertGreater(self.pedir(chat, texto)["cifras"][0]["valor"], 0)

    def test_llm_comun_verifica_cifras_y_no_calcula_plazo(self):
        ruta = "/api/proyectos/desafio-3/consulta?version=V01"
        with patch.object(llm, "disponible", return_value=True), patch.object(llm, "pedir_json") as pedir_llm:
            pedir_llm.return_value = ({"tema":"presupuesto","texto":"Consulte el presupuesto suministrado.","cifras":[]},
                                      {"aceptado":True})
            r = self.pedir(ruta, {"texto":"¿Cuál es el presupuesto?"})
            self.assertEqual(r["origen"], "llm")
            self.assertTrue(r["verificacion"]["ok"])
            pedir_llm.reset_mock()
            self.assertEqual(self.pedir(ruta, {"texto":"¿Cuál es el SPI?"})["tema"], "plazo")
            pedir_llm.assert_not_called()
            pedir_llm.return_value = ({"tema":"presupuesto","texto":"Son 999999999 soles.","cifras":[]},
                                      {"aceptado":True})
            self.assertNotEqual(self.pedir(ruta, {"texto":"¿Presupuesto?"})["origen"], "llm")


if __name__ == "__main__":
    unittest.main()
