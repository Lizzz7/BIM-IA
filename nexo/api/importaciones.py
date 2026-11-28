"""Frontera HTTP del asistente; independiente de la existencia de una obra activa."""
import base64
import binascii
import json
import os
from pathlib import Path
from urllib.parse import urlparse

from nexo import bootstrap
from nexo.modulos.importaciones.infraestructura.archivos import validar_nombre

PREFIJO = "/api/importaciones"
MAX_CARGA = int(os.environ.get("NEXO_MAX_IMPORTACION_MB", "32")) * 1024 * 1024


def atender(h):
    ruta = urlparse(h.path).path.rstrip("/")
    if ruta == "/ia/importaciones.js" and h.command == "GET":
        h._enviar(200, (Path(__file__).resolve().parents[1] / "web/importaciones.js").read_bytes(),
                  "application/javascript; charset=utf-8")
        return True
    if not (ruta == PREFIJO or ruta.startswith(PREFIJO + "/")):
        return False
    try:
        servicio = bootstrap.importaciones()
        puede = h.quien()[0] == "ingeniero" and not h.cookies().get("nexo_vista")
        if h.command == "GET" and ruta == PREFIJO + "/proyectos":
            h._enviar(200, {"ok": True, "puede_importar": puede,
                           "proyectos": servicio.listar_proyectos() if puede else []})
            return True
        if h.command != "POST":
            raise LookupError("Ruta de importación inexistente.")
        # Cerrar ante rechazo evita interpretar el cuerpo pendiente como otra petición.
        if not puede:
            raise PermissionError("Solo el ingeniero fuera de una vista compartida puede importar.")
        origen = h.headers.get("Origin")
        if h.headers.get("Sec-Fetch-Site") == "cross-site" or (
                origen and urlparse(origen).netloc != h.headers.get("Host")):
            raise PermissionError("Origen externo no permitido.")
        if h.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            raise ValueError("Se requiere Content-Type: application/json.")
        if h.headers.get("Transfer-Encoding"):
            raise ValueError("Envíe una carga con Content-Length, no por fragmentos.")
        n = int(h.headers.get("Content-Length", "0"))
        if not 0 < n <= MAX_CARGA:
            raise ValueError(f"Carga no válida; máximo {MAX_CARGA // 2**20} MB incluyendo codificación.")
        cuerpo = h.rfile.read(n)
        if len(cuerpo) != n:
            raise ValueError("Carga incompleta.")
        p = json.loads(cuerpo)
        if not isinstance(p, dict):
            raise ValueError("Se esperaba un objeto JSON.")
        if ruta == PREFIJO + "/proyectos":
            respuesta = {"proyecto": servicio.crear_proyecto(p.get("nombre"))}
        elif ruta == PREFIJO + "/previsualizar":
            archivos = p.get("archivos")
            if not isinstance(archivos, list) or not 1 <= len(archivos) <= 10:
                raise ValueError("Cargue entre 1 y 10 archivos.")
            decodificados = []
            for a in archivos:
                if not isinstance(a, dict):
                    raise ValueError("Archivo no válido.")
                nombre = validar_nombre(a.get("nombre"))
                try:
                    contenido = base64.b64decode(a.get("base64", ""), validate=True)
                except (ValueError, TypeError, binascii.Error):
                    raise ValueError(f"{nombre}: contenido base64 no válido.") from None
                if not contenido:
                    raise ValueError(f"{nombre}: archivo vacío.")
                decodificados.append({"nombre": nombre, "contenido": contenido,
                                       "tipo": a.get("tipo", "presupuesto"), "mapeo": a.get("mapeo")})
            respuesta = servicio.previsualizar(p.get("proyecto_id"), decodificados, p.get("inicio"))
        elif ruta == PREFIJO + "/confirmar":
            respuesta = {"proyecto": servicio.confirmar(p.get("proyecto_id"), p.get("importacion_id"))}
        else:
            raise LookupError("Ruta de importación inexistente.")
        h._enviar(200, {"ok": True, **respuesta})
    except Exception as ex:
        h.close_connection = True
        h._error(ex)
    return True
