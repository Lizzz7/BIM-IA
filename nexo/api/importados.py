"""No exponer el borrador de una obra importada a lectores sin publicación."""
from nexo.modulos.avances.aplicacion import versiones


def atender_get(h, modelo, ruta):
    if "normalizado" not in modelo.F or h.quien()[0] == "ingeniero" or versiones.en_vista() is not None:
        return False
    if not ruta.startswith("/api/") or ruta in ("/api/modelos", "/api/ping"):
        return False
    if ruta == "/api/ia/panorama":
        from nexo.modulos.proyectos.aplicacion.panorama import resumir
        h._enviar(200, {"ok":True, **resumir({
            "partidas":[],"elementos":[],"pie":{},"publicacion_pendiente":True,
            "nexo":{"modelo":modelo.id,"version":modelo.version}})})
        return True
    if ruta == "/api/datos":
        h._enviar(200, {"ok": True, "modelo": modelo.nombre, "inicio": modelo.normal["inicio"],
                       "pie": {"gg":0,"ut":0,"igv":0}, "niveles": [], "capitulos": {}, "partidas": [],
                       "elementos": [], "registroGlobal": "", "parametrosFaltan": [],
                       "nexo": {"modelo":modelo.id,"version":modelo.version}, "publicacion_pendiente": True,
                       "importado": True, "capacidades": {"cronograma":False,"geometria":False},
                       "advertencias": ["El ingeniero aún no compartió una versión de este proyecto."]})
    elif ruta == "/api/geometria":
        h._enviar(200, {"elementos":[]})
    elif ruta == "/api/ia/estado":
        h._enviar(200, {"ok":True,"rol":"lector","puede_escribir":False,"solo_lectura":True,
                       "roles_activos":True,"llm_activo":False,"llm":{},"modelos_ml":{},
                       "version_vista":None,"ultima_version":None,"modelo":modelo.resumen(),"huellas":{},
                       "publicacion_pendiente":True})
    else:
        raise PermissionError("El ingeniero aún no compartió una versión de este proyecto.")
    return True
