"""Versiones JSON inmutables con publicación por rename. Un proceso escritor."""
from datetime import datetime, timezone
from contextlib import nullcontext
import json
from pathlib import Path
import re
import shutil
import threading
import uuid

from nexo.plataforma.persistencia.archivos import escribir_json
from nexo.modulos.importaciones.dominio.formato import texto

ID = re.compile(r"^p-[a-f0-9]{32}$")
TOKEN = re.compile(r"^[a-f0-9]{32}$")
_lock = threading.RLock()


def validar_nombre(nombre):
    """Nombre portable entre Windows/Linux, nunca una ruta elegida por el cliente."""
    if not isinstance(nombre, str) or not nombre or len(nombre) > 120 or nombre != nombre.strip(" .") or any(
            c in nombre for c in '/\\<>:"|?*\x00\r\n'):
        raise ValueError("Nombre de archivo no válido.")
    if nombre.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL"} | {
            f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10)}:
        raise ValueError("Nombre de archivo reservado por Windows.")
    return nombre


class RepositorioImportaciones:
    def __init__(self, raiz, estado=None, candado=None):
        self.raiz = Path(raiz)
        self.estado = Path(estado) if estado else None
        self.candado = candado or (lambda _: nullcontext())

    def _ruta(self, proyecto_id):
        if not isinstance(proyecto_id, str) or not ID.fullmatch(proyecto_id):
            raise ValueError("Identificador de proyecto importado no válido.")
        return self.raiz / proyecto_id

    def proyecto(self, proyecto_id):
        ruta = self._ruta(proyecto_id) / "proyecto.json"
        if not ruta.is_file():
            raise LookupError("Proyecto inexistente.")
        return json.loads(ruta.read_text(encoding="utf-8"))

    def crear(self, nombre):
        nombre = texto(nombre, "Nombre del proyecto", 100)
        p = {"id": "p-" + uuid.uuid4().hex, "nombre": nombre, "creado": datetime.now(timezone.utc).isoformat()}
        escribir_json(self._ruta(p["id"]) / "proyecto.json", p)
        return p

    def listar(self):
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(self.raiz.glob("p-*/proyecto.json"))]

    def preparar(self, proyecto_id, normal, originales, huella):
        self.proyecto(proyecto_id)
        token = uuid.uuid4().hex
        carpeta = self._ruta(proyecto_id) / ".importaciones" / token
        carpeta.mkdir(parents=True)
        try:
            for a in originales:
                nombre = validar_nombre(a["nombre"])
                (carpeta / "originales").mkdir(exist_ok=True)
                (carpeta / "originales" / nombre).write_bytes(a["contenido"])
            escribir_json(carpeta / "normalizado.json", normal)
            escribir_json(carpeta / "preparacion.json", {"huella": huella})
        except Exception:
            shutil.rmtree(carpeta)
            raise
        return token

    def confirmar(self, proyecto_id, token):
        if not isinstance(token, str) or not TOKEN.fullmatch(token):
            raise ValueError("Identificador de importación no válido.")
        with _lock, self.candado(proyecto_id):
            proyecto = self.proyecto(proyecto_id)
            raiz = self._ruta(proyecto_id)
            previas = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(raiz.glob("*/modelo.json"))]
            previas.sort(key=lambda m: int(m["version"][1:]))
            for m in previas:
                if m.get("importacion_id") == token:
                    return {**m, "reintento": True}
            carpeta = raiz / ".importaciones" / token
            if not (carpeta / "preparacion.json").is_file():
                raise LookupError("Vista previa inexistente o perteneciente a otro proyecto.")
            prep = json.loads((carpeta / "preparacion.json").read_text(encoding="utf-8"))
            for m in previas:
                if m.get("huella_importacion") == prep["huella"]:
                    return {**m, "reintento": True}
            self._comprobar_historial(proyecto_id, carpeta, previas)
            version = f"V{len(previas)+1:04d}"
            destino = raiz / version
            if destino.exists():
                raise FileExistsError("La versión ya existe; vuelva a intentar.")
            man = {"id": proyecto_id, "nombre": proyecto["nombre"], "version": version,
                   "formato": "nexo-proyecto/1", "archivos": {"normalizado": "normalizado.json"},
                   "importacion_id": token, "huella_importacion": prep["huella"],
                   "publicado": datetime.now(timezone.utc).isoformat()}
            escribir_json(carpeta / "modelo.json", man)
            carpeta.rename(destino)
            return {**man, "reintento": False}

    def _comprobar_historial(self, proyecto_id, carpeta, previas):
        """No dejar avances huérfanos ni reinterpretar unidades de registros anteriores."""
        if not previas or self.estado is None:
            return
        ruta = self.estado / proyecto_id / "registros.json"
        if not ruta.is_file():
            return
        reg = json.loads(ruta.read_text(encoding="utf-8"))
        nueva = json.loads((carpeta / "normalizado.json").read_text(encoding="utf-8"))
        anterior = json.loads((self._ruta(proyecto_id) / previas[-1]["version"] / "normalizado.json").read_text(encoding="utf-8"))
        ps = {p["item"]: p for p in nueva["partidas"]}
        anteriores = {p["item"]: p for p in anterior["partidas"]}
        elementos = {str(e["alias"]): e for e in nueva["elementos"]}
        vinculadas = {v["item"] for e in nueva["elementos"] for v in e["partidas"]}
        for eid, cadena in [("0", reg.get("global", ""))] + [
                (k, e.get("registro", "")) for k, e in reg.get("elementos", {}).items()]:
            for linea in cadena.split(";"):
                if not linea:
                    continue
                item = linea.split("|")[1]
                if item not in ps or ps[item]["und"] != anteriores.get(item, {}).get("und"):
                    raise ValueError(f"{item}: no se puede eliminar ni cambiar la unidad mientras tenga registros.")
                if eid == "0" and item in vinculadas:
                    raise ValueError(f"{item}: ya tiene avances globales. Migre esos avances antes de vincular elementos.")
                if eid != "0" and not any(v["item"] == item for v in elementos.get(eid, {}).get("partidas", [])):
                    raise ValueError(f"{eid}/{item}: no se puede quitar un vínculo con avances registrados.")
