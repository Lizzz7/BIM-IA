"""NEXO OBRA + IA · servidor único (Mac/Linux/Windows, sin Revit; local o en la nube).

1. Emula el complemento de Revit (mismas rutas que NexoObraNO): /api/ping, /api/datos, /api/geometria, POST /api/metrado.
2. Varios modelos con versiones: el modelo de cada petición se elige con ?modelo=&version= o la cookie nexo_modelo.
3. Capa de IA: /api/ia/*.
4. Sirve el panel ORIGINAL del repo e inyecta /ia/nexo_ia.js al enviarlo (el archivo del repo no se modifica).

Variables de entorno
  NEXO_REPO, NEXO_MODELOS, NEXO_ESTADO          rutas (ver nexo_ia/datos.py)
  PORT / NEXO_PUERTO, NEXO_HOST                  dónde escuchar (en la nube: NEXO_HOST=0.0.0.0)
  NEXO_SOLO_LECTURA=1                            nadie registra metrado ni decide (link de vitrina)
  NEXO_TOKEN=<secreto>                           para escribir hay que entrar una vez con /entrar?token=<secreto>
  NEXO_INGENIEROS="ana:clave1,luis:clave2"       roles: con clave = ingeniero (registra, sube nubes, comparte);
                                                 sin clave = lector (personal de obra: ve la última versión compartida)
  NEXO_TOKEN_ADMIN=<secreto>                     para publicar versiones: POST /api/admin/publicar (cabecera X-Nexo-Admin)
  NEXO_LLM_POR_MINUTO=30                         límite de llamadas a la IA por IP
  NEXO_MAX_NUBE_MB=400                           tamaño máximo de una nube de puntos o IFC subido (avance por dron)
  NEXO_LLM y las del proveedor                   ver nexo_ia/llm.py
"""
import contextlib
import gzip
import hmac
import io
import json
import os
import re
import shutil
import sys
import threading
import time
import zipfile
from collections import defaultdict, deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from nexo_ia import (auditor, bitacora, consultas, costos, escaneo, exportar, ifc_modelo, llm, narrador, nube_io, parte_diario,
                     simulacion, sintetico)
from nexo_ia.metrado import guardar_registros, registrar, sumas  # noqa: F401  (se re-exportan: pruebas y scripts)
from nexo_ia import datos as D
from nexo import bootstrap
from nexo.modulos.avances.aplicacion import versiones
from nexo.modulos.presupuestos.aplicacion import precios_vigentes
from nexo.integraciones.revit import puente as revit

AQUI = Path(__file__).resolve().parents[2] / "nexo-ia"
JS = Path(__file__).resolve().parents[1] / "web" / "nexo_ia.js"
HOST = os.environ.get("NEXO_HOST", "127.0.0.1")
PUERTO = int(os.environ.get("PORT") or os.environ.get("NEXO_PUERTO") or 8770)
SOLO_LECTURA = os.environ.get("NEXO_SOLO_LECTURA") == "1"
TOKEN = os.environ.get("NEXO_TOKEN", "")
TOKEN_ADMIN = os.environ.get("NEXO_TOKEN_ADMIN", "")
INGENIEROS = {c.split(":", 1)[1].strip(): c.split(":", 1)[0].strip()                 # {clave: nombre}
              for c in os.environ.get("NEXO_INGENIEROS", "").split(",") if ":" in c and c.split(":", 1)[1].strip()}
LLM_POR_MINUTO = int(os.environ.get("NEXO_LLM_POR_MINUTO", "30"))
MAX_ZIP = int(os.environ.get("NEXO_MAX_MB", "200")) * 1024 * 1024
MAX_NUBE = int(os.environ.get("NEXO_MAX_NUBE_MB", "400")) * 1024 * 1024
ID_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

candado = D.candado                          # un candado por (modelo, uso): un modelo no bloquea a otro


# ---------------------------------------------------------------- emulación del complemento
def claves():
    """Claves de ingeniero vigentes: las personales de NEXO_INGENIEROS y, si existe, NEXO_TOKEN («equipo»)."""
    c = dict(INGENIEROS)
    if TOKEN:
        c.setdefault(TOKEN, "equipo")
    return c


def datos_actuales():
    m = D.actual()
    d = json.loads(json.dumps(D.datos_base()))
    reg = D.leer_registros()
    for e in d["elementos"]:
        n = reg["elementos"].get(str(e["id"]))
        if n:
            e["registro"], e["obs"] = n.get("registro", ""), n.get("obs", "")
    d["registroGlobal"] = reg.get("global", "")
    d["archivoRegistros"] = f"estado/{m.id}/registros.json"
    d["nexo"] = {"modelo": m.id, "version": m.version}
    return d


# ---------------------------------------------------------------- IA (cachés por modelo)
_aud = {}


def auditoria():
    """Se recalcula solo si cambian la versión de datos o los registros. Candado propio por modelo:
    mientras se audita, el resto del servidor (datos, 3D, otros modelos) sigue respondiendo."""
    m = D.actual()
    if "normalizado" in m.F:
        from nexo.modulos.importaciones.aplicacion.auditoria import auditar
        r = auditar(m, D.leer_registros())
        dec = versiones.decisiones()
        r["hallazgos"] = [dict(h, decision=dec.get(h["id"])) for h in r["hallazgos"]]
        return r
    if m.id == "desafio-3":
        return {"hallazgos": [], "modelos": {}, "advertencia": "Auditoría oficial en el módulo Control."}
    ult = D.estado() / "escaneo_ultimo.json"
    v = versiones.en_vista()
    clave = (m.version, m.huellas["version_datos"], precios_vigentes.vigentes()["n"]) + (
        (("v", v["n"], v["hash"]),) if v else (D.ruta_registros().stat().st_mtime_ns, ult.stat().st_mtime_ns if ult.exists() else 0))
    with candado("auditoria"):
        c = _aud.get((m.id, v["n"] if v else None))
        if not c or c[0] != clave:
            t = time.time()
            res = auditor.auditar()
            res["calculado_en_ms"] = int((time.time() - t) * 1000)
            _aud[(m.id, v["n"] if v else None)] = c = (clave, res)
            if not v:
                bitacora.anotar("auditoria", n=len(res["hallazgos"]), impacto=res["impacto_total_soles"], ms=res["calculado_en_ms"])
    a = dict(c[1])
    dec = versiones.decisiones()
    a["hallazgos"] = [dict(h, decision=dec.get(h["id"])) for h in a["hallazgos"]]
    a["modelo"] = m.resumen()
    return a


def panorama(corte=None):
    """Todo lo que dibujan los gráficos del inicio: composición del presupuesto, curva por mes, capítulos, SPI, dron y
    hallazgos. No calcula nada nuevo: reutiliza costos.resumen(), el cronograma, el último escaneo y la auditoría."""
    aud = auditoria()
    r = costos.resumen(corte, escaneo_ultimo=escaneo.ultimo(), auditoria=aud)
    hoy = r["corte"]
    meses = []
    for per in D.cronograma().get("periodos", []):
        if per["desde"] > hoy:
            ev_mes = None                               # futuro: solo programado
        else:
            ev_mes = round(costos.ev(per["desde"], min(per["hasta"], hoy)), 2)
        meses.append({"n": per["n"], "desde": per["desde"], "hasta": per["hasta"], "pv": round(per.get("pv_mes") or 0, 2), "ev": ev_mes})
    reglas = {}
    for h in aud["hallazgos"]:
        x = reglas.setdefault(h["regla"], {"regla": h["regla"], "nombre": h["nombre"], "n": 0, "soles": 0.0, "pendientes": 0})
        x["n"] += 1
        x["soles"] += abs(h["impacto_soles"] or 0)
        x["pendientes"] += not (h.get("decision") or {}).get("decision") or (h.get("decision") or {}).get("decision") == "pendiente"
    u = escaneo.ultimo()
    capacidades = {"presupuesto":bool(D.partidas()), "cronograma":bool(D.cronograma().get("actividades")),
                   "dron": "normalizado" not in D.actual().F}
    return {"corte": hoy, "modelo": D.actual().resumen(), "capacidades":capacidades,
            "presupuesto": r["presupuesto"], "programado": r["programado"] if capacidades["cronograma"] else None, "valorizado": r["valorizado"],
            "saldo": r["saldo"], "avance_pct": r["avance_pct"], "programado_pct": r["programado_pct"] if capacidades["cronograma"] else None, "spi": r["spi"],
            "estado_plazo": r["estado_plazo"], "meses": meses,
            "capitulos": [c for c in r["por_capitulo"] if c["presupuesto"] > 0],
            "dron": u and {"fecha": u["fecha"], "conteo": u["avance"]["conteo"], "avance_pct": u["avance"]["total"]["avance_pct"]},
            "hallazgos": sorted(({**x, "soles": round(x["soles"], 2)} for x in reglas.values()), key=lambda x: -x["n"]),
            "elementos": len(D.elementos())}


def hallazgo_por_id(hid):
    h = next((x for x in auditoria()["hallazgos"] if x["id"] == hid), None)
    if not h:
        raise ValueError(f"No existe el hallazgo {hid} en la versión actual de datos.")
    return h


# ---------------------------------------------------------------- publicar una versión (zip)
def publicar(cuerpo: bytes, autor: str):
    """Recibe un zip con modelo.json + archivos exportados por el complemento. Crea modelos/<id>/<version>/.
    Las versiones son inmutables: publicar dos veces la misma versión se rechaza."""
    if len(cuerpo) > MAX_ZIP:
        raise ValueError(f"El zip supera {MAX_ZIP // 2**20} MB")
    z = zipfile.ZipFile(io.BytesIO(cuerpo))
    nombres = z.namelist()
    raiz = ""
    if "modelo.json" not in nombres:                  # admite zip con una carpeta raíz
        cands = [n for n in nombres if n.endswith("/modelo.json") and n.count("/") == 1]
        if not cands:
            raise ValueError("El zip no contiene modelo.json")
        raiz = cands[0][:-len("modelo.json")]
    man = json.loads(z.read(raiz + "modelo.json"))
    mid, ver = str(man.get("id", "")), str(man.get("version", ""))
    if not (ID_OK.match(mid) and ID_OK.match(ver)):
        raise ValueError("id y version deben ser texto simple (letras, números, . _ -)")
    destino = D.MODELOS / mid / ver
    if destino.exists():
        raise FileExistsError(f"La versión {mid} {ver} ya existe; publica una versión nueva.")
    tmp = D.MODELOS / mid / f".subiendo-{ver}-{threading.get_ident()}"
    tmp.mkdir(parents=True)
    try:
        for n in nombres:
            if not n.startswith(raiz) or n.endswith("/"):
                continue
            rel = Path(n[len(raiz):])
            if rel.is_absolute() or ".." in rel.parts:
                raise ValueError(f"Ruta no permitida en el zip: {n}")
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            with z.open(n) as src, open(tmp / rel, "wb") as dst:
                shutil.copyfileobj(src, dst)
        man.setdefault("publicado", time.strftime("%Y-%m-%dT%H:%M:%S"))
        man.setdefault("autor", autor)
        (tmp / "modelo.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
        falt = D._modelo_de_carpeta(tmp).faltantes()
        if falt:
            raise ValueError(f"Faltan archivos en la versión: {falt}")
        tmp.rename(destino)                           # aparece completa o no aparece
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return {"id": mid, "version": ver, "ruta": str(destino)}


# ---------------------------------------------------------------- límite de llamadas a la IA
_llamadas = defaultdict(deque)
_ll_lock = threading.Lock()


def limitar(ip, pesado=False):
    """Límite por IP para el LLM y, siempre, para lo que consume mucha CPU (escaneo, simulación)."""
    if not (pesado or llm.disponible()):
        return
    ahora = time.time()
    with _ll_lock:
        q = _llamadas[ip]
        while q and ahora - q[0] > 60:
            q.popleft()
        if len(q) >= LLM_POR_MINUTO:
            raise PermissionError(f"Demasiadas consultas a la IA ({LLM_POR_MINUTO}/min). Espera un momento.")
        q.append(ahora)


# ---------------------------------------------------------------- HTTP
_bytes = {}
_bytes_lock = threading.Lock()


def cacheado(nombre, clave, generar):
    """Guarda (crudo, gzip) por modelo y clave: 100 usuarios pidiendo lo mismo = 1 serialización y 1 compresión."""
    k = (D.actual().id, D.actual().version, nombre)
    with _bytes_lock:
        c = _bytes.get(k)
        if c and c[0] == clave:
            return c[1], c[2]
    crudo = generar()
    if not isinstance(crudo, (bytes, bytearray)):
        crudo = json.dumps(crudo, ensure_ascii=False, default=str).encode("utf-8")
    gz = gzip.compress(crudo, 6)
    with _bytes_lock:
        _bytes[k] = (clave, crudo, gz)
    return crudo, gz


def panel_html(lectura=False):
    html = D.PANEL.read_text(encoding="utf-8")
    h = html.lower().find("</head>")                  # tema BIMbo: después del <style> del panel, para sobrescribir solo el aspecto
    if h >= 0:
        html = html[:h] + '<link rel="stylesheet" href="/ia/bimbo.css">\n' + html[h:]
    # La cookie elige el panel al navegar; cada pestaña fija su contexto para que
    # cambiar de obra en otra pestaña no desvíe consultas ni registros.
    contexto = json.dumps({"modelo": D.actual().id, "version": D.actual().version}).replace("<", "\\u003c")
    fijar = """<script>window.NEXO_CONTEXTO=CONTEXTO;
(() => { const original=window.fetch.bind(window);
window.fetch=(input,opciones) => {
  const url=new URL(input instanceof Request ? input.url : input,location.href);
  if(url.origin===location.origin && url.pathname.startsWith('/api/') && !url.pathname.startsWith('/api/importaciones/')){
    for(const [k,v] of Object.entries(window.NEXO_CONTEXTO))if(!url.searchParams.has(k))url.searchParams.set(k,v);
    input=input instanceof Request ? new Request(url,input) : url;
  }
  return original(input,opciones);
};
document.addEventListener('click',event=>{
  const a=event.target.closest?.('a[href]');if(!a)return;
  const url=new URL(a.href,location.href);
  if(url.origin===location.origin && url.pathname.startsWith('/api/')){
    for(const [k,v] of Object.entries(window.NEXO_CONTEXTO))if(!url.searchParams.has(k))url.searchParams.set(k,v);
    a.href=url.href;
  }
},true);
})();</script>""".replace("CONTEXTO;", contexto + ";")
    html = html.replace("<head>", "<head>" + fijar, 1)
    desafio = D.actual().id == "desafio-3"
    importado = "normalizado" in D.actual().F
    if desafio or importado:
        html = re.sub(r"const CRONO = [^\n]*\nconst SNAP", "const CRONO = null;\nconst SNAP", html, count=1)
    if importado:
        html = html.replace("<head>", '<head><script>window.NEXO_PROYECTO_IMPORTADO=true;</script>', 1)
        html = html.replace("<head>", "<head><script>window.NEXO_SOLO_LECTURA=" + json.dumps(lectura) + ";</script>", 1)
        html = html.replace('|| !!window.NEXO_PROYECTO_DESAFIO?.lectura;', '|| !!window.NEXO_PROYECTO_DESAFIO?.lectura || !!window.NEXO_SOLO_LECTURA;')
        html = html.replace('`Revit: ${d.modelo}', '`Proyecto: ${d.modelo}')
        html = html.replace('${nf(n.cota,2)} m', '${n.cota == null ? "cota no suministrada" : nf(n.cota,2) + " m"}')
    if desafio:
        config = json.dumps({"lectura": lectura, "version": D.actual().version})
        html = html.replace("<head>", '<head><script>window.NEXO_PROYECTO_DESAFIO=' + config + ";</script>", 1)
    inyeccion = '<script src="/ia/nexo_ia.js"></script>\n<script src="/ia/proyectos.js"></script>\n'
    inyeccion += '<script src="/ia/importaciones.js"></script>\n'
    if desafio:
        inyeccion += '<script src="/ia/proyecto_desafio.js"></script>\n'
    inyeccion += '<script src="/ia/cotizaciones.js"></script>\n'
    inyeccion += '<script src="/ia/bimbo_viz.js"></script>\n'
    i = html.lower().rfind("</body>")
    return (html[:i] + inyeccion + html[i:]) if i >= 0 else html + inyeccion


class Manejador(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):
        sys.stderr.write(f"  {self.ip()} {fmt % a}\n")

    # ---------------- utilidades
    def ip(self):
        return (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip()

    def cookies(self):
        out = {}
        for parte in (self.headers.get("Cookie") or "").split(";"):
            if "=" in parte:
                k, v = parte.strip().split("=", 1)
                out[k] = v
        return out

    def quien(self):
        """(rol, nombre): «ingeniero» con clave válida (o en modo local sin claves), si no «lector»."""
        if SOLO_LECTURA:
            return "lector", None
        c = claves()
        if not c:
            return "ingeniero", None                          # modo local: sin claves configuradas
        dado = self.cookies().get("nexo_token") or self.headers.get("X-Nexo-Token") or ""
        for clave, nombre in c.items():
            if hmac.compare_digest(dado, clave):
                return "ingeniero", nombre
        return "lector", None

    def puede_escribir(self):
        m = D.actual()
        ultima = "normalizado" not in m.F or m.version == sorted(D.registro()[m.id], key=D.clave_version)[-1]
        return self.quien()[0] == "ingeniero" and versiones.en_vista() is None and ultima

    def exigir_escritura(self):
        if versiones.en_vista() is not None:
            raise PermissionError("Estás viendo una versión compartida (solo lectura). Sal de la vista para editar el borrador.")
        if not self.puede_escribir():
            raise PermissionError("Solo lectura: los ingenieros entran una vez con su enlace de acceso para registrar o decidir.")

    def version_en_vista(self):
        """Qué versión de avance ve esta petición: la del enlace compartido (cookie nexo_vista), la última compartida si
        es un lector, o ninguna (borrador vivo) si es ingeniero."""
        e = self.cookies().get("nexo_vista")
        if e:
            v = versiones.por_enlace(e)
            if v:
                return v
        if self.quien()[0] == "lector":
            return versiones.ultima()
        return None

    def con_vista(self, atender):
        try:
            u = urlparse(self.path)
            self.elegir_modelo(parse_qs(u.query))
            v = None if D.actual().id == "desafio-3" or u.path.rstrip("/").lower() in ("/entrar", "/salir") or u.path.lower().startswith("/v/") \
                else self.version_en_vista()
            if v and "normalizado" in D.actual().F:
                D.usar(D.actual().id, v["modelo"]["version"])
        except Exception as ex:          # noqa: BLE001
            self._error(ex)
            return
        with (versiones.vista(v) if v else contextlib.nullcontext()):
            atender()

    def base_url(self):
        proto = self.headers.get("X-Forwarded-Proto") or "http"
        return f"{proto}://{self.headers.get('Host') or f'{HOST}:{PUERTO}'}"

    def elegir_modelo(self, q):
        vista = versiones.en_vista()
        if vista and vista.get("modelo", {}).get("id", "").startswith("p-"):
            return D.usar(vista["modelo"]["id"], vista["modelo"]["version"])
        ck = self.cookies()
        mid = (q.get("modelo") or [ck.get("nexo_modelo")])[0]
        ver = (q.get("version") or [ck.get("nexo_version") if mid == ck.get("nexo_modelo") else None])[0]
        if mid and mid.startswith("p-") and mid not in D.registro():
            raise LookupError("Proyecto importado inexistente. Seleccione otro proyecto.")
        if mid and mid.startswith("p-") and ver and ver not in D.registro()[mid]:
            raise LookupError("Versión importada inexistente.")
        return D.usar(mid, ver or None)

    def _cabeceras(self, codigo, tipo, largo, cache="no-store", extra=None):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(largo))

    def _enviar_cache(self, par, tipo="application/json; charset=utf-8", cache="no-store", extra=None):
        crudo, gz = par
        usa_gz = "gzip" in (self.headers.get("Accept-Encoding") or "")
        cuerpo = gz if usa_gz else crudo
        self._cabeceras(200, tipo, len(cuerpo), cache, {**(extra or {}), **({"Content-Encoding": "gzip"} if usa_gz else {})})
        self.end_headers()
        self.wfile.write(cuerpo)

    def _enviar(self, codigo, cuerpo, tipo="application/json; charset=utf-8", cache="no-store", extra=None):
        if not isinstance(cuerpo, (bytes, bytearray)):
            cuerpo = json.dumps(cuerpo, ensure_ascii=False, default=str).encode("utf-8")
        gz = len(cuerpo) > 2048 and "gzip" in (self.headers.get("Accept-Encoding") or "")
        if gz:
            cuerpo = gzip.compress(cuerpo, 5)
        self._cabeceras(codigo, tipo, len(cuerpo), cache, {**(extra or {}), **({"Content-Encoding": "gzip"} if gz else {})})
        self.end_headers()
        self.wfile.write(cuerpo)

    def _error(self, ex):
        if isinstance(ex, (BrokenPipeError, ConnectionResetError)):
            self.close_connection = True
            return  # el navegador cambió de proyecto y canceló la respuesta anterior
        codigo = 403 if isinstance(ex, PermissionError) else 409 if isinstance(ex, FileExistsError) else \
            400 if isinstance(ex, (ValueError, KeyError, zipfile.BadZipFile, json.JSONDecodeError)) else \
            404 if isinstance(ex, LookupError) else 500
        self._enviar(codigo, {"ok": False, "error": f"{ex}" if codigo < 500 else f"{type(ex).__name__}: {ex}"})

    # ---------------- GET
    def do_GET(self):
        if urlparse(self.path).path == "/ia/bimbo.css":
            self._enviar(200, (JS.parent / "bimbo.css").read_bytes(), "text/css; charset=utf-8")
            return
        from nexo.api.importaciones import atender as importar
        if importar(self):
            return
        if urlparse(self.path).path in ("/entrar", "/salir") and not D.listar():
            self._get()
            return
        if urlparse(self.path).path == "/" and not D.listar():
            self._enviar(200, ('<!doctype html><html lang="es"><meta charset="utf-8">'
                              '<title>BIMbo · Proyectos</title><link rel="stylesheet" href="/ia/bimbo.css"><header><h1>BIMbo</h1></header>'
                              '<main><p>Crea tu primer proyecto e importa IFC, CSV o JSON.</p></main>'
                              '<script src="/ia/importaciones.js"></script></html>').encode(), "text/html; charset=utf-8")
            return
        from nexo.api.desafio import atender
        if atender(self):
            return
        self.con_vista(self._get)

    def do_POST(self):
        from nexo.api.importaciones import atender as importar
        if importar(self):
            return
        from nexo.api.desafio import atender
        if atender(self):
            return
        self.con_vista(self._post)

    def _redirigir(self, cookies=()):
        self.send_response(302)
        self.send_header("Location", "/")
        self.send_header("Cache-Control", "no-store")
        for c in cookies:
            self.send_header("Set-Cookie", c)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _get(self):
        u = urlparse(self.path)
        ruta, q = u.path.rstrip("/").lower(), parse_qs(u.query)
        try:
            if ruta == "/entrar":                         # enlace de acceso del ingeniero: deja una cookie y vuelve al panel
                dado = (q.get("token") or [""])[0]
                ok = next((c for c in claves() if dado and hmac.compare_digest(dado, c)), None)
                self._redirigir([f"nexo_token={ok}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000",
                                 "nexo_vista=; Path=/; Max-Age=0"] if ok else [])
                return
            if ruta == "/salir":                          # vuelve a lector (o sale de la vista de una versión)
                self._redirigir(["nexo_token=; Path=/; Max-Age=0", "nexo_vista=; Path=/; Max-Age=0"]
                                if "todo" in q else ["nexo_vista=; Path=/; Max-Age=0"])
                return
            if u.path.lower().startswith("/v/"):          # enlace compartido de una versión de avance
                enlace = u.path[3:].strip("/")
                for mm in D.listar():
                    D.usar(mm["id"])
                    v = versiones.por_enlace(enlace)
                    if v:
                        self._redirigir([f"nexo_vista={enlace}; Path=/; SameSite=Lax",           # dura lo que la sesión del navegador
                                         f"nexo_modelo={mm['id']}; Path=/; SameSite=Lax; Max-Age=2592000"])
                        return
                raise LookupError("El enlace no corresponde a ninguna versión compartida.")
            m = self.elegir_modelo(q)
            v = versiones.en_vista()
            from nexo.api.importados import atender_get as importado_get
            if importado_get(self, m, ruta):
                return
            if "normalizado" in m.F and ruta.startswith("/api/ia/simulacion"):
                raise ValueError("Simulación no disponible: este proyecto no suministra cronograma ni reglas de ejecución.")
            from nexo.api.desafio_panel import atender_get
            if atender_get(self, m, ruta):
                return
            if ruta in ("", "/index.html"):
                extra = {}
                if "modelo" in q:                          # ?modelo=X deja la elección guardada
                    extra["Set-Cookie"] = f"nexo_modelo={m.id}; Path=/; SameSite=Lax; Max-Age=2592000"
                if m.id == "desafio-3" or "normalizado" in m.F:
                    self._enviar(200, panel_html(lectura=not self.puede_escribir() or bool(self.cookies().get("nexo_vista"))).encode("utf-8"),
                                 "text/html; charset=utf-8", extra=extra)
                else:
                    self._enviar_cache(cacheado("panel", D.PANEL.stat().st_mtime_ns, lambda: panel_html().encode("utf-8")),
                                       "text/html; charset=utf-8", extra=extra)
            elif ruta in ("/ia/proyectos.js", "/ia/proyecto_desafio.js"):
                self._enviar(200, (JS.parent / ruta.rsplit("/", 1)[1]).read_bytes(), "application/javascript; charset=utf-8")
            elif ruta == "/ia/nexo_ia.js":
                self._enviar(200, JS.read_bytes(), "application/javascript; charset=utf-8")
            elif ruta == "/ia/bimbo_viz.js":
                self._enviar(200, (JS.parent / "bimbo_viz.js").read_bytes(), "application/javascript; charset=utf-8")
            elif ruta == "/ia/bimbo.css":
                self._enviar(200, (JS.parent / "bimbo.css").read_bytes(), "text/css; charset=utf-8")
            elif ruta == "/ia/cotizaciones.js":
                self._enviar(200, (JS.parent / "cotizaciones.js").read_bytes(), "application/javascript; charset=utf-8")
            elif ruta == "/api/presupuestos":
                self._enviar(200, {"ok": True, "versiones": bootstrap.catalogo_presupuestos().listar()})
            elif ruta == "/api/presupuestos/comparar":
                self._enviar(200, bootstrap.comparar_presupuestos((q.get("a") or ["actual"])[0],
                                                                 (q.get("b") or ["actual"])[0]))
            elif ruta == "/api/presupuestos/recursos":
                p = bootstrap.catalogo_presupuestos().leer((q.get("version_presupuesto") or ["actual"])[0])
                self._enviar(200, {"ok": True, "fuente": p["fuente"], "recursos": list(p["recursos"].values())})
            elif ruta == "/api/ping":
                self._enviar(200, {"ok": True, "version": "nexo-ia", "modelo": m.id, "version_modelo": m.version})
            elif ruta == "/api/datos":
                self._enviar_cache(cacheado(f"datos@{v['n']}" if v else "datos",
                                            (v["hash"] if v else D.ruta_registros().stat().st_mtime_ns, precios_vigentes.vigentes()["n"]),
                                            datos_actuales))
            elif ruta == "/api/geometria":
                # Misma URL para todos los modelos: se usa ETag = versión de datos. El navegador revalida y, si no
                # cambió, recibe 304 sin cuerpo (no se vuelve a bajar el 3D); si cambió de modelo, recibe el nuevo.
                etag = f'"{m.id}-{m.huellas["version_datos"]}"'
                if self.headers.get("If-None-Match") == etag:
                    self._cabeceras(304, "application/json", 0, "no-cache", {"ETag": etag})
                    self.end_headers()
                    return
                self._enviar_cache(cacheado("geo", m.huellas["version_datos"], D.geometria_bytes), cache="no-cache", extra={"ETag": etag})
            elif ruta == "/api/modelos":
                self._enviar(200, {"ok": True, "actual": m.resumen(), "modelos": D.listar()})
            elif ruta == "/api/registros.json":           # mismo formato que registros_<modelo>.json del complemento
                n_av = (q.get("avance") or [None])[0]       # ?avance=N: los registros de esa versión compartida (para Revit)
                if n_av:
                    cuerpo, suf = json.dumps(versiones.leer(int(n_av))["registros"], ensure_ascii=False).encode(), f"-avance{int(n_av)}"
                elif v:
                    cuerpo, suf = json.dumps(D.leer_registros(), ensure_ascii=False).encode(), f"-avance{v['n']}"
                else:
                    cuerpo, suf = D.ruta_registros().read_bytes(), ""
                self._enviar(200, cuerpo, extra={"Content-Disposition": f'attachment; filename="registros_{m.id}-{m.version}{suf}.json"'})
            elif ruta == "/api/ia/estado":
                rol, nombre = self.quien()
                ult = versiones.indice()[-1:] or [None]
                self._enviar(200, {"ok": True, "llm": llm.descripcion(), "llm_activo": llm.disponible(),
                                   "solo_lectura": SOLO_LECTURA, "puede_escribir": self.puede_escribir(),
                                   "rol": rol, "nombre": nombre, "roles_activos": bool(claves()),
                                   "version_vista": versiones.ficha(v) if v else None, "ultima_version": ult[0],
                                   "por_enlace": bool(v and self.cookies().get("nexo_vista")),
                                   "modelo": m.resumen(), "huellas": m.huellas, "modelos_ml": auditoria()["modelos"]})
            elif ruta == "/api/avance/versiones":        # historial de versiones compartidas + integridad de la cadena
                self._enviar(200, {"ok": True, "versiones": versiones.indice()[::-1], "cadena": versiones.verificar_cadena()})
            elif ruta.startswith("/api/avance/versiones/"):
                self._enviar(200, {"ok": True, **versiones.ficha(versiones.leer(int(ruta.rsplit("/", 1)[1])))})
            elif ruta == "/api/avance/pendiente":         # lo que el borrador tiene y aún no se compartió (solo ingenieros)
                if v or self.quien()[0] != "ingeniero":
                    raise PermissionError("Solo los ingenieros ven el borrador.")
                self._enviar(200, {"ok": True, **versiones.pendiente()})
            elif ruta == "/api/precios":                  # P.U. vigentes: historial de aprobaciones y cotizaciones por aprobar
                pv = precios_vigentes.vigentes()
                self._enviar(200, {"ok": True, "vigente": {k: pv[k] for k in ("n", "fecha", "autor")},
                                   "versiones": precios_vigentes.indice()[::-1], "cadena": precios_vigentes.verificar_cadena(),
                                   "revisiones": precios_vigentes.revisiones()})
            elif ruta == "/api/revit/parametros.json":    # parametros_revit_<modelo>.json con el P.U. vigente (Dynamo / NexoAplicarVZ)
                d, info = revit.parametros_revit()
                self._enviar(200, json.dumps(d, ensure_ascii=False, indent=1).encode(), extra={
                    "Content-Disposition": f'attachment; filename="parametros_revit_{d["modelo"]}.json"'})
            elif ruta == "/api/revit/paquete.zip":        # lo mismo + aplicar.json + instrucciones
                cuerpo, info = revit.paquete_zip()
                self._enviar(200, cuerpo, "application/zip", extra={
                    "Content-Disposition": f'attachment; filename="revit_{m.id}_precios_v{info["version_precios"]}.zip"'})
            elif ruta == "/api/revit/resumen":
                self._enviar(200, {"ok": True, **revit.parametros_revit()[1], **revit.huerfanos()})
            elif ruta == "/api/avance/comparar":
                a, b = int((q.get("a") or [0])[0]), int((q.get("b") or [0])[0])
                self._enviar(200, {"ok": True, "a": a, "b": b,
                                   **versiones.diferencia(versiones.leer(a) if a else None, versiones.leer(b))})
            elif ruta == "/api/ia/auditoria":
                self._enviar(200, {"ok": True, **auditoria()})
            elif ruta == "/api/ia/escaneo":               # último escaneo procesado de este modelo
                self._enviar(200, escaneo.ultimo() or {"ok": True, "vacio": True})
            elif ruta == "/api/ia/escaneo/ifc":           # georreferencia del IFC cargado (si hay)
                self._enviar(200, ifc_modelo.georef() or {"ok": True, "vacio": True})
            elif ruta == "/api/ia/escaneo/simulada.ply":  # la última nube sintética TAL CUAL saldría de WebODM (antes de alinear)
                p = D.estado() / "nube_simulada.ply"
                if not p.exists():
                    raise LookupError("Todavía no se generó una nube sintética")
                self._enviar(200, p.read_bytes(), "application/octet-stream",
                             extra={"Content-Disposition": f'attachment; filename="{p.name}"'})
            elif ruta == "/api/ia/escaneo/nube.bin":      # nube alineada para el visor (binario compacto)
                self._enviar(200, escaneo.vista_binaria(), "application/octet-stream")
            elif ruta == "/api/ia/escaneo/nube.ply":      # la misma nube, con color, para CloudCompare / ReCap / Revit
                self._enviar(200, escaneo.vista_ply_bytes(), "application/octet-stream",
                             extra={"Content-Disposition": f'attachment; filename="nube_alineada_{m.id}.ply"'})
            elif ruta == "/api/ia/bitacora":
                self._enviar(200, {"ok": True, "eventos": bitacora.leer(min(int((q.get("n") or [200])[0]), 2000),
                                                                       (q.get("tarea") or [None])[0])})
            elif ruta == "/api/ia/escaneo/historial":
                h = escaneo.historial()
                if v:                                     # en una versión compartida: solo los vuelos hasta ese momento
                    h = [x for x in h if x["procesado"] <= v["fecha"]]
                self._enviar(200, {"ok": True, "escaneos": h})
            elif ruta == "/api/ia/costos":                # costos y presupuesto (mismas fórmulas que el panel) + IA
                corte = (q.get("corte") or [None])[0]
                self._enviar(200, {"ok": True, **costos.resumen(corte[:10] if corte else None,
                                                               escaneo_ultimo=escaneo.ultimo(), auditoria=auditoria())})
            elif ruta == "/api/ia/panorama":              # datos para los gráficos de BIMbo (solo lectura, mismas fórmulas)
                corte = ((q.get("corte") or [""])[0][:10]) or None
                self._enviar(200, {"ok": True, **panorama(corte)})
            elif ruta == "/api/ia/costos/modelo":         # BIM 5D: partida por partida, cuánto sale del modelo
                self._enviar(200, {"ok": True, **costos.desde_modelo(), "cambio_version": costos.cambio_version()})
            elif ruta in ("/api/ia/simulacion/etapas", "/api/ia/simulacion/etapas.bin"):   # la obra construyéndose (solo memoria)
                corte = ((q.get("corte") or [""])[0][:10]) or None
                if not simulacion._nubes:
                    limitar(self.ip(), pesado=True)
                with candado("simulacion"):
                    meta, binario = simulacion.etapas(corte, int((q.get("semilla") or [7])[0]))
                if ruta.endswith(".bin"):
                    self._enviar(200, binario, "application/octet-stream")
                else:
                    self._enviar(200, meta)
            elif ruta == "/api/ia/export/powerbi.zip":
                self._enviar(200, exportar.zip_powerbi(auditoria()), "application/zip", extra={
                    "Content-Disposition": f'attachment; filename="nexo_powerbi_{m.id}-{m.version}.zip"'})
            elif ruta == "/api/ia/bitacora.jsonl":
                p = bitacora.ruta()
                self._enviar(200, p.read_bytes() if p.exists() else b"", "application/x-ndjson; charset=utf-8",
                             extra={"Content-Disposition": f'attachment; filename="bitacora_ia_{m.id}.jsonl"'})
            else:
                self._enviar(404, {"ok": False, "error": f"No existe GET {u.path}"})
        except Exception as ex:          # noqa: BLE001
            self._error(ex)

    # ---------------- POST
    def _post(self):
        u = urlparse(self.path)
        ruta, q = u.path.rstrip("/").lower(), parse_qs(u.query)
        try:
            if "normalizado" in D.actual().F:
                consulta = ruta == "/api/ia/parte" and (self.quien()[0] == "ingeniero" or versiones.en_vista() is not None)
                if not consulta:
                    if not self.puede_escribir():
                        self.close_connection = True
                    self.exigir_escritura()
                if ruta.startswith(("/api/ia/escaneo", "/api/ia/simulacion", "/api/revit/")):
                    self.close_connection = True
                    raise ValueError("Integración de ejecución no configurada para este proyecto importado. Use el visor y el registro manual.")
            if D.actual().id == "desafio-3" and ruta not in (
                    "/api/metrado", "/api/presupuestos/cotizar", "/api/presupuestos/cotizar/confirmar"):
                self.close_connection = True
                raise ValueError("Función sin datos compatibles en Desafío 3. Use el registro manual o la auditoría oficial.")
            if D.actual().id == "desafio-3" and self.cookies().get("nexo_vista"):
                self.close_connection = True
                raise PermissionError("Sal de la vista compartida para registrar en el borrador")
            if D.actual().id == "desafio-3" and self.quien()[0] != "ingeniero":
                self.close_connection = True
                raise PermissionError("El lector solo consulta la publicación")
            n = int(self.headers.get("Content-Length") or 0)
            if n < 0:
                raise ValueError("Longitud de petición no válida.")
            origen = self.headers.get("Origin")
            if origen and urlparse(origen).netloc != self.headers.get("Host"):
                raise PermissionError("Origen externo no permitido.")
            if ruta == "/api/admin/publicar":
                if not TOKEN_ADMIN or not hmac.compare_digest(self.headers.get("X-Nexo-Admin") or "", TOKEN_ADMIN):
                    raise PermissionError("Falta o no coincide X-Nexo-Admin (NEXO_TOKEN_ADMIN).")
                if n > MAX_ZIP:
                    raise ValueError(f"El zip supera {MAX_ZIP // 2**20} MB")
                r = publicar(self.rfile.read(n), self.headers.get("X-Nexo-Autor") or self.ip())
                D.usar(r["id"], r["version"])
                bitacora.anotar("publicar", **r)

                def precalcular(mid=r["id"], ver=r["version"]):   # ML + auditoría en segundo plano
                    try:
                        D.usar(mid, ver); auditoria()
                    except Exception as ex:  # noqa: BLE001
                        print(f"[publicar] no se pudo precalcular {mid} {ver}: {ex}")
                threading.Thread(target=precalcular, daemon=True).start()
                self._enviar(200, {"ok": True, **r, "modelos": D.listar()})
                return
            if ruta == "/api/ia/escaneo/ifc":             # cuerpo = .ifc del proyecto (coordenadas compartidas)
                self.exigir_escritura()
                if n > MAX_NUBE:
                    raise ValueError(f"El IFC supera {MAX_NUBE // 2**20} MB")
                self.elegir_modelo(q)
                with candado("escaneo"):
                    self._enviar(200, {"ok": True, **ifc_modelo.cargar(self.rfile.read(n), (q.get("nombre") or ["modelo.ifc"])[0])})
                return
            if ruta == "/api/ia/escaneo/subir":           # cuerpo = archivo de nube (.ply/.las/.laz/.xyz/.pts) tal cual
                self.exigir_escritura()
                limitar(self.ip(), pesado=True)
                if n > MAX_NUBE:
                    raise ValueError(f"La nube supera {MAX_NUBE // 2**20} MB: submuestréala (p. ej. 3-5 cm) en CloudCompare o WebODM")
                self.elegir_modelo(q)
                nombre = os.path.basename((q.get("nombre") or ["nube.ply"])[0])[:120]
                nube, rgb = nube_io.leer_con_color(self.rfile.read(n), nombre)
                with candado("escaneo"):
                    self._enviar(200, escaneo.procesar(nube, (q.get("fecha") or [None])[0], nombre, rgb=rgb))
                return
            if n > 2 * 1024 * 1024:
                raise ValueError("Petición demasiado grande")
            ped = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(ped, dict):
                raise ValueError("Se esperaba un objeto JSON.")
            self.elegir_modelo(q)
            if ruta == "/api/precios/aprobar":           # el ingeniero aprueba una cotización (o P.U. manuales) → precios vigentes
                self.exigir_escritura()
                self._enviar(200, precios_vigentes.aprobar(self.quien()[1] or (ped.get("autor") or "")[:80] or self.ip(),
                                                           ped.get("nota", ""), ped.get("revision"), ped.get("cambios")))
            elif ruta == "/api/revit/importar-avance":    # registros_<modelo>.json de Revit → borrador (aplicar=false: solo muestra)
                if ped.get("aplicar"):
                    self.exigir_escritura()
                self._enviar(200, revit.importar_avance(ped.get("registros"), bool(ped.get("aplicar")), self.quien()[1] or self.ip()))
            elif ruta == "/api/avance/compartir":          # «Compartir cambios»: crea la versión N y su enlace
                self.exigir_escritura()
                with candado("escaneo"):
                    self._enviar(200, versiones.compartir(self.quien()[1] or (ped.get("autor") or "")[:80] or self.ip(),
                                                          ped.get("nota", ""), auditoria(), self.base_url()))
            elif ruta == "/api/metrado":
                if not ped.get("simular"):
                    self.exigir_escritura()
                ped["_usuario"] = self.quien()[1] or self.ip()
                self._enviar(200, registrar(ped))
            elif ruta == "/api/presupuestos/cotizar":
                self._enviar(200, bootstrap.proponer_cotizacion(ped))
            elif ruta == "/api/presupuestos/cotizar/confirmar":
                self.exigir_escritura()
                self._enviar(200, bootstrap.guardar_cotizacion(ped))
            elif ruta == "/api/ia/narrar":
                limitar(self.ip())
                self._enviar(200, {"ok": True, **narrador.narrar(hallazgo_por_id(ped["id"]), forzar=bool(ped.get("forzar")) and self.puede_escribir())})
            elif ruta == "/api/ia/decision":
                self.exigir_escritura()
                if ped.get("decision") not in ("aceptado", "descartado", "pendiente"):
                    raise ValueError("decision debe ser aceptado, descartado o pendiente")
                h = hallazgo_por_id(ped["id"])
                ev = bitacora.anotar("decision", hallazgo=h["id"], regla=h["regla"], decision=ped["decision"],
                                     motivo=(ped.get("motivo") or "")[:500],
                                     usuario=(self.quien()[1] or ped.get("usuario") or "anónimo")[:80],
                                     ip=self.ip(), impacto_soles=h["impacto_soles"])
                self._enviar(200, {"ok": True, "evento": ev})
            elif ruta == "/api/ia/simulacion":           # SOLO SIMULACIÓN: no escribe nada (permitida en solo lectura)
                limitar(self.ip(), pesado=True)
                with candado("simulacion"):
                    self._enviar(200, simulacion.simular((str(ped.get("corte") or "")[:10] or None), int(ped.get("semilla", 7))))
            elif ruta == "/api/ia/escaneo/demo":         # nube sintética con verdad conocida, generada desde el modelo
                self.exigir_escritura()
                limitar(self.ip(), pesado=True)
                fecha = str(ped.get("fecha") or "2027-06-30")[:10]
                with candado("escaneo"):
                    con_ifc = bool(ped.get("desde_ifc")) and ifc_modelo.georef() is not None
                    nube, verdad, _, rgb = sintetico.generar(fecha, semilla=int(ped.get("semilla", 7)),
                                                             falsos_registrados=int(ped.get("falsos", 2)),
                                                             ruido=float(ped.get("ruido", 0.02)), huecos=float(ped.get("huecos", 0.15)),
                                                             desde_ifc=con_ifc, coords_ifc=con_ifc)
                    nube_io.escribir_ply(D.estado() / "nube_simulada.ply", nube, rgb)
                    nombre = f"sintética {fecha} desde {'el IFC, en coordenadas UTM' if con_ifc else 'el modelo del panel'} (semilla {verdad['semilla']})"
                    self._enviar(200, escaneo.procesar(nube, fecha, nombre, verdad=verdad, rgb=rgb))
            elif ruta == "/api/ia/parte":                # chat del parte diario: registra trabajos o responde de costos
                texto = str(ped.get("texto", ""))[:2000]
                if "normalizado" in D.actual().F and not consultas.es_pregunta(texto):
                    raise ValueError("En este proyecto BIMbo responde consultas. Registre las cantidades explícitas desde Partidas o el visor.")
                if consultas.es_pregunta(texto):
                    limitar(self.ip())
                    corte = (str(ped.get("corte") or "")[:10] or None)
                    r = consultas.responder(texto, corte, escaneo.ultimo(), auditoria())
                    bitacora.anotar("consulta", texto=texto, tema=r["tema"], corte=r["corte"], origen=r["origen"],
                                    proveedor=r.get("proveedor"), modelo=r.get("modelo"),
                                    verificacion=r.get("verificacion"), ms=r.get("ms"), usuario=self.ip())
                    self._enviar(200, {"ok": True, **r})
                else:
                    limitar(self.ip())
                    self._enviar(200, {"ok": True, "tipo": "parte", **parte_diario.procesar(texto, ped.get("fecha"))})
            else:
                self._enviar(404, {"ok": False, "error": f"No existe POST {u.path}"})
        except Exception as ex:          # noqa: BLE001
            self._error(ex)


def main():
    modelos = D.listar()
    if not modelos:
        print("Sin proyectos publicados: use «Importar proyecto» para cargar su primera obra.")
    print(f"Repo (solo lectura): {D.REPO}\nModelos publicados: {D.MODELOS}\nEstado (registros, bitácora, caché): {D.ESTADO}")
    print("Preparando modelos (la primera vez entrena el ML de cada versión vigente)…")
    for mm in modelos:
        D.usar(mm["id"])
        a = auditoria()
        print(f"  · {mm['id']} {mm['vigente']} ({len(mm['versiones'])} versión/es): {len(D.elementos())} elementos, "
              f"{len(a['hallazgos'])} hallazgos, datos v.{D.huellas()['version_datos']}")
    print(f"  LLM: {llm.PROVEEDOR} · {llm.MODELO}" + ("" if llm.disponible() else "  (sin modelo: redacción por plantilla)"))

    def precalentar_escaneo():                   # puntos de referencia del modelo (≈5 s por versión)
        for mm in modelos:
            try:
                D.usar(mm["id"])
                if "normalizado" in D.actual().F:
                    continue  # sin supuestos de ejecución ni georreferencia heredados
                escaneo.referencia()
                if not ifc_modelo.georef() and mm["id"] == modelos[0]["id"]:     # IFC dejado en el repo: se carga solo
                    for ifc in sorted((D.REPO / "3_Modelo_y_parametros").glob("*.ifc")):
                        print(f"[escaneo] cargando georreferencia desde {ifc.name}…")
                        ifc_modelo.cargar(ifc.read_bytes(), ifc.name)
                        break
                if ifc_modelo.georef():
                    ifc_modelo.mallas_en_modelo()
            except Exception as ex:  # noqa: BLE001
                print(f"[escaneo] {mm['id']}: {ex}")
    threading.Thread(target=precalentar_escaneo, daemon=True).start()
    modo = "SOLO LECTURA" if SOLO_LECTURA else (f"roles: {len(claves())} clave(s) de ingeniero, el resto lectores" if claves()
                                                else "escritura abierta (modo local)")
    srv = ThreadingHTTPServer((HOST, PUERTO), Manejador)
    srv.daemon_threads = True
    print(f"Abre http://{'127.0.0.1' if HOST in ('0.0.0.0', '') else HOST}:{PUERTO}   [{modo}]")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
