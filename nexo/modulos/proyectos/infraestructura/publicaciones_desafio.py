"""Revisiones y publicaciones aisladas del estado heredado; escrituras atómicas."""
import hashlib
import json
import os
from pathlib import Path
import threading
from datetime import datetime, timezone


_LOCK = threading.RLock()


def serializar(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":"))


def huella(obj):
    return hashlib.sha256(serializar(obj).encode()).hexdigest()


class ArchivoProyecto:
    def __init__(self, raiz=None):
        self.raiz = Path(raiz or os.environ.get("NEXO_ESTADO_DESAFIO", ".nexo-local/desafio-3"))

    def leer(self):
        archivo = self.raiz / "estado.json"
        return json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else {
            "decisiones": [], "publicaciones": [], "ensayos": []}

    def _guardar(self, estado):
        self.raiz.mkdir(parents=True, exist_ok=True)
        temporal = self.raiz / "estado.tmp"
        try:
            with temporal.open("w", encoding="utf-8") as f:
                f.write(serializar(estado))
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporal, self.raiz / "estado.json")
        finally:
            temporal.unlink(missing_ok=True)

    def decidir(self, fila, decision, motivo, autor):
        if decision not in ("confirmar", "descartar", "consultar") or not motivo.strip():
            raise ValueError("Indique decisión válida y motivo")
        with _LOCK:
            estado = self.leer()
            dato = {"fila": fila, "decision": decision, "motivo": motivo.strip()[:2000], "autor": autor}
            if estado["decisiones"] and all(estado["decisiones"][-1].get(k) == v for k, v in dato.items()):
                return estado["decisiones"][-1]
            dato["fecha"] = datetime.now(timezone.utc).isoformat()
            estado["decisiones"].append(dato)
            self._guardar(estado)
            return dato

    def publicar(self, resultado, autor):
        if any(not p["completo"] for p in resultado["presupuestos"].values()):
            raise ValueError("No publicar: existen elementos bloqueados")
        with _LOCK:
            self.ultima()  # no extender una cadena previamente alterada
            estado = self.leer()
            contenido = {"resultado": resultado, "decisiones": estado["decisiones"]}
            # El tiempo de ejecución no cambia la identidad de los resultados.
            contenido = json.loads(serializar(contenido))
            contenido["resultado"]["metricas"].pop("procesamiento_ms", None)
            digest = huella(contenido)
            if estado["publicaciones"] and estado["publicaciones"][-1]["contenido_hash"] == digest:
                return estado["publicaciones"][-1]
            publicacion = {"n": len(estado["publicaciones"]) + 1, "autor": autor,
                           "fecha": datetime.now(timezone.utc).isoformat(), "contenido_hash": digest,
                           "anterior": estado["publicaciones"][-1]["hash"] if estado["publicaciones"] else None,
                           **contenido}
            publicacion["hash"] = huella(publicacion)
            estado["publicaciones"].append(publicacion)
            self._guardar(estado)
            return publicacion

    def ultima(self):
        publicaciones = self.leer()["publicaciones"]
        anterior = None
        for p in publicaciones:
            if p["anterior"] != anterior or p["hash"] != huella({k: v for k, v in p.items() if k != "hash"}):
                raise ValueError("Integridad de publicaciones inválida")
            if p["contenido_hash"] != huella({"resultado": p["resultado"], "decisiones": p["decisiones"]}):
                raise ValueError("Contenido de publicación alterado")
            anterior = p["hash"]
        return publicaciones[-1] if publicaciones else None

    def ensayo(self, datos, autor):
        from nexo.modulos.presupuestos.dominio.proyecto_parametrico import numero
        if datos.get("alcance") != "auditoria-9-registros-v01":
            raise ValueError("Alcance permitido: auditoria-9-registros-v01")
        for k in ("manual_segundos", "asistido_segundos"):
            if numero(datos.get(k)) <= 0:
                raise ValueError("Tiempos positivos requeridos")
        if not str(datos.get("procedimiento", "")).strip():
            raise ValueError("Documente tarea equivalente, revisión humana y condiciones")
        dato = {k: datos[k] for k in ("alcance", "manual_segundos", "asistido_segundos", "procedimiento")}
        dato.update(autor=autor, fecha=datetime.now(timezone.utc).isoformat(),
                    naturaleza="Medición declarada por operador; no verificada automáticamente")
        with _LOCK:
            estado = self.leer()
            estado["ensayos"].append(dato)
            self._guardar(estado)
        return dato
