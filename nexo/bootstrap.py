"""Punto de composición. La API solicita servicios aquí; no construye reglas de negocio."""
def importaciones():
    from nexo.modulos.importaciones.aplicacion.servicio import Importaciones
    from nexo.modulos.importaciones.infraestructura.archivos import RepositorioImportaciones
    from nexo.modulos.proyectos.infraestructura import repositorio_archivos as datos
    from nexo.integraciones.csv.importar import leer as csv
    from nexo.integraciones.json.importar import leer as json
    from nexo.integraciones.ifc.importar import leer as ifc
    return Importaciones(RepositorioImportaciones(datos.MODELOS, datos.ESTADO,
                         lambda mid: datos.candado_proyecto(mid, "registros")), {
        "csv": lambda b, n, op: csv(b, n, op.get("tipo", "presupuesto"), op.get("mapeo")),
        "json": lambda b, n, op: json(b, n),
        "ifc": lambda b, n, op: ifc(b, n),
    })


def procesar_desafio():
    from nexo.integraciones.desafio_3.adaptador import cargar
    from nexo.modulos.proyectos.aplicacion.desafio import procesar
    from nexo.modulos.proyectos.infraestructura.repositorio_archivos import REPO
    return procesar(lambda: cargar(REPO / "desafio_3"))


def catalogo_presupuestos():
    from nexo.modulos.proyectos.infraestructura import repositorio_archivos as datos
    from nexo.modulos.presupuestos.infraestructura.catalogo_archivos import CatalogoArchivos
    modelo = datos.actual()
    if modelo.id == "desafio-3":
        from nexo.integraciones.desafio_3.catalogo_panel import CatalogoDesafio
        return CatalogoDesafio(modelo)
    return CatalogoArchivos(modelo, datos.registro().get(modelo.id, {}))


def proponer_cotizacion(pedido):
    from nexo.modulos.presupuestos.aplicacion.casos_uso.actualizar_cotizacion import ejecutar
    return ejecutar(catalogo_presupuestos(), pedido)


def comparar_presupuestos(anterior, nueva):
    from nexo.modulos.presupuestos.aplicacion.casos_uso.comparar_versiones import ejecutar
    return ejecutar(catalogo_presupuestos(), anterior, nueva)


def guardar_cotizacion(pedido):
    from nexo.modulos.proyectos.infraestructura import repositorio_archivos as datos
    from nexo.modulos.presupuestos.infraestructura.repositorio_archivos import RevisionesJSON
    with datos.candado("cotizaciones"):
        propuesta = proponer_cotizacion(pedido)
        propuesta["modelo"] = datos.actual().resumen()
        identidad = RevisionesJSON(datos.estado() / "cotizaciones").guardar(propuesta)
    return {"ok": True, "id": identidad, "estado": "Propuesta, no aprobada",
            "aviso": "Revisión guardada; no cambia el presupuesto vigente ni las valorizaciones cerradas."}


def main():
    from nexo.api.http import main as iniciar
    iniciar()


if __name__ == "__main__":
    main()
