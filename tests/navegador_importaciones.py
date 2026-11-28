"""Asistente real en Chromium: primera obra CSV, segunda JSON y navegación existente."""
from http.server import ThreadingHTTPServer
import json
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
    with tempfile.TemporaryDirectory() as tmp, patch.object(D, "MODELOS", Path(tmp)/"modelos"), \
            patch.object(D, "ESTADO", Path(tmp)/"estado"), patch.object(D, "REPO", Path(tmp)/"sin-repo"), \
            patch.object(http, "INGENIEROS", {}), patch.object(http, "TOKEN", ""), patch.object(http, "SOLO_LECTURA", False):
        servidor = ThreadingHTTPServer(("127.0.0.1", 0), http.Manejador)
        servidor.daemon_threads = True
        hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
        hilo.start()
        base = f"http://127.0.0.1:{servidor.server_port}"
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
                contexto = browser.new_context(viewport={"width":1440,"height":1000})
                contexto.add_init_script("sessionStorage.setItem('bimbo_saludo','1')")
                page = contexto.new_page()
                errores = []
                page.on("pageerror", lambda e: errores.append(str(e)))
                page.goto(base)
                page.locator("#nxImportar").click()
                page.locator("#nxNombre").fill("Obra CSV")
                page.locator("#nxCrear").click()
                page.wait_for_function("document.querySelector('#nxProyecto').value.startsWith('p-')")
                page.locator("#nxInicio").fill("2026-11-01")
                page.locator("#nxFicheros").set_input_files({"name":"obra.csv","mimeType":"text/csv",
                    "buffer":b"Clave,Detalle,Unidad,Cantidad,Precio\nA-1,Piso,m2,100,25.50\n"})
                page.wait_for_function("document.querySelector('#nxEstado').textContent.includes('Archivos listos')")
                page.locator("#nxValidar").click()
                page.wait_for_selector('[data-campo="item"]')
                assert page.locator("#nxConfirmar").is_disabled()
                for campo, columna in {"item":"Clave","desc":"Detalle","und":"Unidad","metrado":"Cantidad","pu":"Precio"}.items():
                    page.locator(f'[data-campo="{campo}"]').select_option(columna)
                page.locator("#nxValidar").click()
                page.wait_for_function("!document.querySelector('#nxConfirmar').disabled")
                page.locator("#nxConfirmar").click()
                page.wait_for_function("typeof S !== 'undefined' && S.datos?.importado && S.geo !== null")
                a = page.evaluate("S.datos.nexo.modelo")
                assert page.evaluate("BAC()") == 2550
                assert page.evaluate("CRONO === null")
                page.wait_for_selector("#bvHero")
                page.wait_for_selector('[data-pag="dron"]')
                assert page.title().startswith("BIMbo")
                page.evaluate("""() => {
                    const el=document.querySelector('[data-tip]');
                    el.dataset.tip='<img src=x onerror="window.xssBimbo=true">';
                    el.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:30,clientY:200}));
                }""")
                assert page.locator(".bv-tip img").count() == 0
                assert not page.evaluate("!!window.xssBimbo")
                if not page.locator("#bvGlobo").is_visible():
                    page.locator("#bvBot").click()
                page.locator("#bvHablar").click()
                page.locator("#iaTexto").fill("¿Cuál es el presupuesto?")
                page.locator("#iaInterp").click()
                page.wait_for_function("document.querySelector('#iaChat').textContent.includes('2,550.00')")
                page.locator("#bbVenChat [data-cerrar]").click()
                for seccion in ("inicio","visor","partidas","parte","dron","cronograma","valorizaciones","control","config"):
                    page.locator(f'[data-pag="{seccion}"]').click()
                    assert page.locator("#pag-"+seccion).is_visible()
                # Registrar con la misma API usada por el formulario nativo.
                reg = page.evaluate("""async () => {
                    const r=await api('/api/metrado',{method:'POST',headers:{'Content-Type':'application/json'},
                    body:JSON.stringify({fecha:'2026-11-02',request_id:'browser-a',registros:[{id:0,item:'A-1',cantidad:5}]})});
                    await cargarDatos();return r;
                }""")
                assert reg["guardado"]
                page.locator("#nxImportar").click()
                page.locator("#nxNombre").fill("Obra JSON")
                page.locator("#nxCrear").click()
                page.wait_for_function("document.querySelector('#nxProyecto').selectedOptions[0].textContent === 'Obra JSON'")
                datos={"inicio":"2026-11-01","partidas":[{"item":"B","desc":"Pintura","und":"m2","metrado":20,"pu":10}],
                       "elementos":[{"id":"pared-externa","tipo":"Pared","nivel":"Nivel 1"}],
                       "vinculos":[{"elemento_id":"pared-externa","item":"B","metrado":20}],
                       "geometria":[{"id":"pared-externa","v":[0,0,0,1,0,0,0,1,0]}]}
                page.locator("#nxFicheros").set_input_files({"name":"obra.json","mimeType":"application/json","buffer":json.dumps(datos).encode()})
                page.wait_for_function("document.querySelector('#nxEstado').textContent.includes('Archivos listos')")
                page.locator("#nxValidar").click()
                page.wait_for_function("!document.querySelector('#nxConfirmar').disabled")
                page.locator("#nxConfirmar").click()
                try:
                    page.wait_for_function("typeof S !== 'undefined' && S.datos?.modelo === 'Obra JSON' && S.geo !== null")
                except Exception:
                    print("Diagnóstico JSON:", page.evaluate("typeof S === 'undefined' ? null : ({modelo:S.datos?.modelo,geo:S.geo,pagina:S.pag})"), errores)
                    raise
                assert page.evaluate("BAC()") == 200
                assert page.evaluate("S.datos.registroGlobal") == ""
                assert page.evaluate("S.geo.elementos.length") == 1
                page.wait_for_selector("#bvRobot")
                page.evaluate("BIMbo.abrirChat()")
                page.locator("#iaTexto").fill("¿Cuál es el presupuesto?")
                page.locator("#iaInterp").click()
                page.wait_for_function("document.querySelector('#iaChat').textContent.includes('200.00')")
                assert "2,550.00" not in page.locator("#iaChat").inner_text()
                page.locator("#bbVenChat [data-cerrar]").click()
                # Dos pestañas comparten cookies pero no deben compartir el proyecto activo.
                otra = page.context.new_page()
                otra.goto(base+"/?modelo="+a)
                otra.wait_for_function("typeof S !== 'undefined' && S.datos?.modelo === 'Obra CSV' && S.geo !== null")
                assert page.evaluate("fetch('/api/datos').then(r=>r.json()).then(d=>d.modelo)") == "Obra JSON"
                completo=page.evaluate("""async () => {
                    await api('/api/metrado',{method:'POST',headers:{'Content-Type':'application/json'},
                        body:JSON.stringify({fecha:'2026-11-02',request_id:'browser-b',
                            registros:[{id:S.els[0].id,item:'B',cantidad:20}]})});
                    await cargarDatos();return estadoReal(S.els[0]);
                }""")
                assert completo == 2
                otra.close()
                page.wait_for_selector("#iaModelo")
                page.locator("#iaModelo").select_option(a)
                page.wait_for_function("typeof S !== 'undefined' && S.datos?.modelo === 'Obra CSV' && S.geo !== null")
                assert page.evaluate("S.datos.registroGlobal.includes('|5.0;')")
                assert not errores, errores
                browser.close()
                print("OK: importación CSV/JSON, mapeo, panel común, navegación y separación de avances.")
        finally:
            servidor.shutdown()
            servidor.server_close()
            hilo.join()


if __name__ == "__main__":
    main()
