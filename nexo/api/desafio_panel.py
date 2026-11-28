"""Presentación del desafío por las rutas comunes del programa, sin otra aplicación."""
from copy import deepcopy

from nexo.modulos.proyectos.infraestructura import repositorio_archivos as D
from nexo.modulos.proyectos.infraestructura.publicaciones_desafio import ArchivoProyecto


def fotografia(modelo, registros):
    snap = deepcopy(modelo.instantanea)
    for e in snap["datos"]["elementos"]:
        n = registros.get("elementos", {}).get(str(e["id"]), {})
        e["registro"], e["obs"] = n.get("registro", ""), n.get("obs", "")
    snap["datos"]["registroGlobal"] = registros.get("global", "")
    snap["datos"]["nexo"] = {"modelo": modelo.id, "version": modelo.version}
    return snap


def contexto(handler, modelo):
    ingeniero = handler.quien()[0] == "ingeniero" and not handler.cookies().get("nexo_vista")
    if ingeniero:
        return fotografia(modelo, D.leer_registros()), None
    pub = ArchivoProyecto().ultima()
    if pub and modelo.version in pub["resultado"].get("panel", {}):
        return deepcopy(pub["resultado"]["panel"][modelo.version]), pub
    # Contrato vacío para la misma interfaz, sin filtrar cantidades ni borradores.
    return {"datos": {
        "ok": True, "modelo": modelo.nombre, "inicio": modelo.proyecto["fecha"],
        "pie": {"gg": 0, "ut": 0, "igv": 0}, "niveles": [], "capitulos": {},
        "partidas": [], "elementos": [], "registroGlobal": "", "parametrosFaltan": [],
        "nexo": {"modelo": modelo.id, "version": modelo.version},
        "publicacion_pendiente": True, "capacidades": {"cronograma": False},
    }, "geo": {"elementos": []}}, None


def panorama(handler, modelo, corte=None):
    from collections import defaultdict
    from nexo.modulos.proyectos.aplicacion.panorama import resumir
    snap, pub = contexto(handler, modelo)
    resultado = (pub or {}).get("resultado") or (modelo.resultado if not snap["datos"].get("publicacion_pendiente") else {})
    decisiones = (pub or {}).get("decisiones", []) if pub else (
        ArchivoProyecto().leer()["decisiones"] if not snap["datos"].get("publicacion_pendiente") else [])
    revisadas = {d["fila"] for d in decisiones if d["decision"] in ("confirmar","descartar")}
    conteos = defaultdict(lambda: {"n":0,"pendientes":0})
    for fila in resultado.get("auditoria", {}).get("registros", []):
        for h in fila["hallazgos"]:
            conteos[h["tipo"]]["n"] += 1
            conteos[h["tipo"]]["pendientes"] += fila["fila"] not in revisadas
    # Sin estimar pérdidas ni decisiones monetarias a partir del número de observaciones.
    hallazgos = [{"regla":k,"nombre":k,**conteo,"soles":None} for k,conteo in conteos.items()]
    return resumir(snap["datos"], corte, hallazgos)


def atender_get(handler, modelo, ruta):
    if modelo.id != "desafio-3":
        return False
    if ruta in ("/api/presupuestos", "/api/presupuestos/comparar", "/api/presupuestos/recursos"):
        if handler.quien()[0] != "ingeniero" or handler.cookies().get("nexo_vista"):
            raise PermissionError("El catálogo de trabajo es del ingeniero; consulte la publicación")
        return False  # mismos casos de uso y mismas rutas que el proyecto anterior
    if ruta == "/api/ia/panorama":
        from urllib.parse import parse_qs, urlparse
        corte = (parse_qs(urlparse(handler.path).query).get("corte") or [None])[0]
        handler._enviar(200, {"ok":True, **panorama(handler, modelo, corte)})
        return True
    permitidas = {"/api/datos", "/api/geometria", "/api/registros.json", "/api/ia/estado"}
    if ruta not in permitidas:
        if ruta.startswith("/api/") and ruta not in ("/api/modelos", "/api/ping"):
            raise ValueError("Función sin datos compatibles en este proyecto; revise Configuración.")
        return False
    snap, pub = contexto(handler, modelo)
    if ruta == "/api/datos":
        handler._enviar(200, snap["datos"])
    elif ruta == "/api/geometria":
        handler._enviar(200, snap["geo"])
    elif ruta == "/api/registros.json":
        reg = pub["resultado"]["registros_panel"] if pub else (
            D.leer_registros() if handler.quien()[0] == "ingeniero" else {"elementos": {}, "global": ""})
        handler._enviar(200, reg)
    else:
        from nexo.integraciones.ia import llm
        rol, nombre = handler.quien()
        handler._enviar(200, {"ok": True, "rol": rol, "nombre": nombre, "llm": llm.descripcion(),
                             "llm_activo": llm.disponible(), "modelos_ml": {},
                             "modelo": modelo.resumen(), "huellas": modelo.huellas,
                             "puede_escribir": rol == "ingeniero" and not handler.cookies().get("nexo_vista"),
                             "ultima_version": {"n": pub["n"], "fecha": pub["fecha"]} if pub else None})
    return True
