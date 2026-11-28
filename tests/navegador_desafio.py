"""Recorrido real Chromium. Requiere playwright y `python -m playwright install chromium`."""
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    from playwright.sync_api import sync_playwright
    from nexo.api import http
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"NEXO_ESTADO_DESAFIO": tmp}), \
            patch.object(http, "INGENIEROS", {"prueba-browser": "ana"}), \
            patch.object(http, "TOKEN", ""), patch.object(http, "SOLO_LECTURA", False):
        servidor = ThreadingHTTPServer(("127.0.0.1", 0), http.Manejador)
        hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
        hilo.start()
        base = f"http://127.0.0.1:{servidor.server_port}"
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                cliente = browser.new_context()
                lectura = cliente.new_page()
                errores = []
                lectura.on("pageerror", lambda e: errores.append(str(e)))
                lectura.goto(base + "/proyectos/desafio-3")
                lectura.wait_for_function("document.querySelector('#estado').textContent.includes('aún no publicó')")
                assert not lectura.locator("#contenido").is_visible()
                ingeniero = browser.new_context()
                ingeniero.add_cookies([{"name": "nexo_token", "value": "prueba-browser", "url": base}])
                page = ingeniero.new_page()
                page.on("pageerror", lambda e: errores.append(str(e)))
                page.goto(base + "/proyectos/desafio-3")
                page.wait_for_selector("#contenido:not([hidden])")
                assert page.locator("#hallazgos article").count() == 9
                page.locator("#version").select_option("V02")
                page.locator("#buscar").fill("N1-D01-M01")
                page.locator("#filas button").first.click()
                assert "V02" in page.locator("#elemento").inner_text()
                assert "id_anfitrion" in page.locator("#elemento").inner_text()
                page.locator("#asistir").click()
                page.wait_for_function("document.querySelector('#explicacion').textContent.includes('[reglas]')")
                formulario = page.locator('form[data-fila="3"]')
                formulario.locator("textarea").fill("Duplicado revisado desde el elemento.")
                formulario.locator("button").click()
                page.wait_for_function("document.querySelector('#estado').textContent.includes('Decisión conservada')")
                page.once("dialog", lambda d: d.accept())
                page.locator("#publicar").click()
                page.wait_for_function("document.querySelector('#estado').textContent.includes('Publicación')")
                lectura.reload()
                lectura.wait_for_selector("#contenido:not([hidden])")
                assert "publicada" in lectura.locator("#estado").inner_text()
                assert not lectura.locator("#publicar").is_visible()
                assert lectura.locator('form[data-fila]').count() == 0
                assert "Duplicado revisado" in lectura.locator("#decisiones").inner_text()
                lectura.set_viewport_size({"width": 390, "height": 844})
                assert lectura.locator("h1").is_visible()
                assert not errores, errores
                browser.close()
                print("OK Chromium: lector sin borrador, ingeniero, elemento, asistente, decisión, publicación, cliente y móvil.")
        finally:
            servidor.shutdown()
            servidor.server_close()
            hilo.join()


if __name__ == "__main__":
    main()
