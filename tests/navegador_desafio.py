"""Regresión: mismo panel BIMbo, nueve páginas, visor, registros y roles."""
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
    from nexo.modulos.proyectos.infraestructura import repositorio_archivos as D
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"NEXO_ESTADO_DESAFIO": tmp+"/publicaciones"}), \
            patch.object(D, "ESTADO", Path(tmp)/"registros"), \
            patch.object(http, "INGENIEROS", {"prueba-browser": "ana"}), \
            patch.object(http, "TOKEN", ""), patch.object(http, "SOLO_LECTURA", False):
        servidor = ThreadingHTTPServer(("127.0.0.1", 0), http.Manejador)
        servidor.daemon_threads = True
        hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
        hilo.start()
        base = f"http://127.0.0.1:{servidor.server_port}"
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
                ingeniero = browser.new_context(viewport={"width":1440,"height":1000})
                ingeniero.add_init_script("sessionStorage.setItem('bimbo_saludo','1')")
                ingeniero.add_cookies([{"name":"nexo_token","value":"prueba-browser","url":base}])
                page = ingeniero.new_page()
                errores = []
                page.on("pageerror", lambda e: errores.append(str(e)))
                page.goto(base + "/")
                page.wait_for_function("typeof S !== 'undefined' && S.geo !== null")
                page.wait_for_selector("#iaModelo")
                page.wait_for_selector('[data-pag="dron"]')
                navegacion = page.locator("#rail a").all_text_contents()
                tema = page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--bg')")
                assert page.evaluate("S.datos.nexo.modelo") != "desafio-3"
                page.locator("#iaModelo").select_option("desafio-3")
                page.wait_for_function("typeof S !== 'undefined' && S.datos?.nexo?.modelo === 'desafio-3' && S.geo !== null")
                page.wait_for_selector("#iaCompartir")
                page.wait_for_selector('[data-pag="dron"]')
                assert page.locator("#rail a").all_text_contents() == navegacion
                assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--bg')") == tema
                assert page.evaluate("CRONO === null")
                assert page.evaluate("S.geo.elementos.length") == 200
                assert page.evaluate("S.els.length") == 520
                assert page.evaluate("BAC()") == 954969.8
                assert page.evaluate("formatoHTML(periodos()[0].n).includes('<td>EST</td>')")
                assert page.locator(".app").count() == 1
                assert not page.locator('a[href="/proyectos/desafio-3"]').count()
                page.wait_for_selector("#bvHero")
                assert "no se suministró cronograma" in page.locator("#bvHero").inner_text()
                if not page.locator("#bvGlobo").is_visible():
                    page.locator("#bvBot").click()
                page.locator("#bvHablar").click()
                page.locator("#iaTexto").fill("¿Cuál es el presupuesto?")
                page.locator("#iaInterp").click()
                page.wait_for_function("document.querySelector('#iaChat').textContent.includes('954,969.80')")
                page.locator("#bbVenChat [data-cerrar]").click()
                for seccion in ("inicio","visor","partidas","parte","dron","cronograma","valorizaciones","control","config"):
                    page.locator(f'[data-pag="{seccion}"]').click()
                    assert page.locator("#pag-"+seccion).is_visible()
                page.locator('[data-pag="valorizaciones"]').click()
                page.wait_for_function("document.querySelector('#apuRecurso')?.options.length > 0")
                page.locator("#apuRevision details").first.locator("summary").click()
                page.locator("#apuRecurso").select_option("ARQ-001-R03")
                page.locator("#apuPrecio").fill("1.20")
                page.locator("#apuFuente").fill("Cotización de prueba")
                page.locator("#apuAlcance").fill("Misma especificación, entrega y flete.")
                page.locator("#apuProponer").click()
                page.wait_for_selector("#apuPropuesta [data-export]")
                assert "Comparación reconciliada" in page.locator("#apuPropuesta").inner_text()
                page.locator('[data-pag="control"]').click()
                assert page.locator("#d3Auditoria .ia-h").count() == 9
                page.locator("#d3Auditoria [data-d3-el]").first.click()
                assert page.locator("#ladoVisor #d3Evidencia").is_visible()
                assert "Sin geometría localizada" in page.locator("#d3Evidencia").inner_text()
                # Registro nativo, sin una pantalla nueva ni datos ejecutados sembrados.
                page.evaluate("S.selEl=S.els.find(e=>e.id_original==='C-N1-A1').id; pintar()")
                page.locator('#ladoVisor input[data-item="EST-003"]').fill("0.1")
                page.locator("#regEl").click()
                page.wait_for_function("S.porId[S.selEl].ejec['EST-003'] === 0.1")
                page.locator("#d3Asistente").click()
                page.wait_for_function("document.querySelector('#d3Explicacion').textContent.includes('[reglas]')")
                page.locator('[data-pag="control"]').click()
                page.locator('[data-d3-decidir="3"]').click()
                page.locator("#d3Motivo").fill("Duplicado revisado en el mismo panel.")
                page.locator("#dlgBotones button").last.click()
                page.wait_for_function("document.querySelector('#d3Decisiones').textContent.includes('Duplicado revisado')")
                # Lector sin publicación: ni /api/datos ni /api/geometria filtran borrador.
                cliente = browser.new_context()
                cliente.add_cookies([{"name":"nexo_modelo","value":"desafio-3","url":base}])
                lectura = cliente.new_page()
                lectura.on("pageerror", lambda e: errores.append(str(e)))
                lectura.goto(base+"/")
                lectura.wait_for_function("typeof S !== 'undefined' && S.datos?.publicacion_pendiente === true")
                assert lectura.evaluate("S.els.length") == 0
                page.locator("#iaCompartir").click()
                page.locator("#dlgBotones button").last.click()
                page.wait_for_function("document.querySelector('#toast').textContent.includes('Versión compartida')")
                lectura.reload()
                lectura.wait_for_function("typeof S !== 'undefined' && S.datos?.elementos?.length === 520 && S.geo !== null")
                lectura.wait_for_selector('[data-pag="dron"]')
                assert lectura.locator("#rail a").all_text_contents() == navegacion
                assert lectura.evaluate("LECTURA === true")
                assert not lectura.locator("#iaCompartir").count()
                assert lectura.evaluate("S.els.find(e=>e.id_original==='C-N1-A1').ejec['EST-003']") == 0.1
                # Cambiar de versión conserva identidad, programa y visor.
                page.locator("#iaVersion").select_option("V01")
                page.wait_for_function("typeof S !== 'undefined' && S.datos?.nexo?.version === 'V01' && S.geo !== null")
                assert page.evaluate("S.els.find(e=>e.id_original==='C-N1-A1').ejec['EST-003']") == 0.1
                # Regresar al proyecto anterior, sin arrastrar reglas del desafío.
                page.wait_for_selector("#iaModelo")
                page.locator("#iaModelo").select_option("REP0-MOD2")
                page.wait_for_function("typeof S !== 'undefined' && S.datos?.nexo?.modelo === 'REP0-MOD2' && S.geo !== null")
                page.wait_for_selector('[data-pag="dron"]')
                assert page.evaluate("CRONO !== null")
                assert not page.evaluate("!!window.NEXO_PROYECTO_DESAFIO")
                assert page.locator("#rail a").all_text_contents() == navegacion
                assert not errores, errores
                browser.close()
                print("OK Chromium: BIMbo, robot/chat, nueve páginas, selector, visor, registro, evidencia, roles y publicación.")
        finally:
            servidor.shutdown()
            servidor.server_close()
            hilo.join()


if __name__ == "__main__":
    main()
