"""IFC independiente del modelo del panel. GUID propios; no usa Tag de Revit."""
from pathlib import Path
import tempfile


def leer(contenido, nombre):
    try:
        import ifcopenshell
        import ifcopenshell.geom
        import ifcopenshell.util.element as ue
    except ImportError:
        raise ValueError("Lectura IFC no disponible. Instale ifcopenshell desde nexo-ia/requirements.txt.") from None
    with tempfile.TemporaryDirectory(prefix="nexo-ifc-") as tmp:
        ruta = Path(tmp) / "modelo.ifc"
        ruta.write_bytes(contenido)
        try:
            f = ifcopenshell.open(str(ruta))
            elementos = [e for e in f.by_type("IfcElement") if not e.is_a("IfcOpeningElement")]
        except Exception as ex:
            raise ValueError(f"{nombre}: IFC no válido ({type(ex).__name__}).") from None
        if len(elementos) > 100000:
            raise ValueError("IFC supera los 100000 elementos.")
        filas = []
        for e in elementos:
            cont = ue.get_container(e)
            filas.append({"id": e.GlobalId, "tipo": (e.Name or e.is_a())[:250],
                          "nivel": (cont.Name if cont and cont.Name else "Sin nivel")[:250],
                          "grupo": e.is_a(), "fuente": f"{nombre}#GUID={e.GlobalId}"})
        geo, errores = [], []
        settings = ifcopenshell.geom.settings()
        settings.set("use-world-coords", True)
        # Un solo hilo de teselación por carga: no multiplica los recursos del servidor.
        con_forma = [e for e in elementos if e.Representation]
        if con_forma:
            try:
                it = ifcopenshell.geom.iterator(settings, f, 1, include=con_forma)
                coordenadas = 0
                if it.initialize():
                    while True:
                        sh = it.get()
                        vs, caras = sh.geometry.verts, sh.geometry.faces
                        vertices = [float(vs[int(i)*3+j]) for i in caras for j in range(3)]
                        coordenadas += len(vertices)
                        if coordenadas > 9000000:
                            raise ValueError("IFC demasiado detallado: simplifique la geometría (máximo 1 millón de caras).")
                        if vertices:
                            geo.append({"id": sh.guid, "v": vertices})
                        if not it.next():
                            break
            except ValueError:
                raise
            except Exception as ex:
                raise ValueError(f"No se pudo procesar la geometría IFC ({type(ex).__name__}).") from None
        sin_geo = len(filas) - len(geo)
        if sin_geo:
            errores.append(f"{sin_geo} elementos IFC sin geometría procesable; no se inventaron mallas.")
        return {"elementos": filas, "geometria": geo}, {"tipo": "ifc", "errores": [], "advertencias": errores}
