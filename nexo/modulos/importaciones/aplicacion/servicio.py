"""Casos de uso de importación. Los adaptadores y el repositorio se inyectan."""
import hashlib
import json
from nexo.modulos.importaciones.dominio.formato import normalizar
from .puertos import RepositorioImportaciones


class Importaciones:
    def __init__(self, repositorio: RepositorioImportaciones, lectores):
        self.repo, self.lectores = repositorio, lectores

    def crear_proyecto(self, nombre):
        return self.repo.crear(nombre)

    def listar_proyectos(self):
        return self.repo.listar()

    def previsualizar(self, proyecto_id, archivos, inicio=None):
        self.repo.proyecto(proyecto_id)
        if not isinstance(archivos, list) or not 1 <= len(archivos) <= 10:
            raise ValueError("Cargue entre 1 y 10 archivos.")
        nombres, fuentes, detalles, errores, avisos = set(), [], [], [], []
        colecciones = {k: [] for k in ("partidas", "elementos", "vinculos", "geometria")}
        pie = None
        originales = []
        for a in archivos:
            nombre, contenido = a["nombre"], a["contenido"]
            if nombre.casefold() in nombres:
                raise ValueError(f"Nombre de archivo repetido: {nombre}.")
            nombres.add(nombre.casefold())
            extension = nombre.rsplit(".", 1)[-1].lower()
            lector = self.lectores.get(extension)
            if not lector:
                raise ValueError(f"Formato no soportado: {nombre}. Use IFC, CSV o JSON.")
            fuentes.append({"archivo": nombre, "sha256": hashlib.sha256(contenido).hexdigest(), "bytes": len(contenido)})
            originales.append(a)
            try:
                datos, detalle = lector(contenido, nombre, a)
                errores.extend(detalle.get("errores", []))
                avisos.extend(detalle.get("advertencias", []))
                detalles.append({"archivo": nombre, **detalle})
                for k in colecciones:
                    colecciones[k].extend(datos.get(k, []))
                if datos.get("inicio"):
                    if inicio and inicio != datos["inicio"]:
                        raise ValueError("Fechas de inicio en conflicto.")
                    inicio = datos["inicio"]
                if "pie" in datos:
                    if pie is not None and pie != datos["pie"]:
                        raise ValueError("Indirectos en conflicto entre archivos.")
                    pie = datos["pie"]
            except (ValueError, TypeError, AttributeError) as ex:
                errores.append(f"{nombre}: {ex}")
        normal = None
        if not errores:
            try:
                normal = normalizar(**colecciones, inicio=inicio, pie=pie)
                if not normal["inicio"]:
                    errores.append("Seleccione la fecha de inicio del proyecto.")
            except (ValueError, TypeError, AttributeError) as ex:
                errores.append(str(ex))
        resultado = {"ok": True, "confirmable": not errores, "errores": errores, "archivos": detalles,
                     "fuentes": fuentes, "advertencias": avisos + (normal["advertencias"] if normal else []),
                     "resumen": {k: len(v) for k, v in colecciones.items()},
                     "muestra": {k: v[:5] for k, v in colecciones.items() if k != "geometria"},
                     "capacidades": normal["capacidades"] if normal else {}}
        if not errores:
            normal["fuentes"] = fuentes
            normal["advertencias"].extend(avisos)
            huella = hashlib.sha256(json.dumps(normal, sort_keys=True, allow_nan=False).encode()).hexdigest()
            resultado["importacion_id"] = self.repo.preparar(proyecto_id, normal, originales, huella)
        return resultado

    def confirmar(self, proyecto_id, importacion_id):
        return self.repo.confirmar(proyecto_id, importacion_id)
