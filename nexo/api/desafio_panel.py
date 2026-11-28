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


def atender_get(handler, modelo, ruta):
    if modelo.id != "desafio-3":
        return False
    if ruta in ("/api/presupuestos", "/api/presupuestos/comparar", "/api/presupuestos/recursos"):
        if handler.quien()[0] != "ingeniero" or handler.cookies().get("nexo_vista"):
            raise PermissionError("El catálogo de trabajo es del ingeniero; consulte la publicación")
        return False  # mismos casos de uso y mismas rutas que el proyecto anterior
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
