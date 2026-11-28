# NEXO · Guía del código, de principio a fin

Para quien viene de sistemas y quiere saber **qué archivo hace qué**, por dónde pasa una petición y dónde tocar para cambiar algo.

Convenciones:
- Las rutas son relativas a la raíz del repo (`BIM-IA/`).
- «Obra» o «modelo» es lo mismo: `REP0-MOD2`.
- **CD** = costo directo (S/ sin IGV).

---

## 0. La idea en una frase

Revit exporta archivos JSON. NEXO los lee, los sirve al panel web con las **mismas rutas que el complemento de Revit** y agrega encima:
- costos;
- dron;
- auditoría;
- chat;
- versiones.

Todo lo que cambia en obra se guarda en archivos JSON dentro de `nexo-ia/estado/<obra>/`. **No hay base de datos.**

```
 REVIT (equipo civil)                   NEXO (este código)                          NAVEGADOR
 ───────────────────                    ──────────────────                          ─────────
 .rvt ──NexoMetrados──► metrados_*.json ┐
      ──NexoObraNO────► instantánea.html├─► proyectos/ (lee, huella) ─┐
 cronograma_nexo.py ──► parametros_*.json│                             │
                     ──► nexo_no_datos.json┘                           ▼
                                                    api/http.py  ◄──── fetch ──── 1_Panel/index.html
                                                    (portero)                     + web/nexo_ia.js
                                                         │                        + web/cotizaciones.js
                                                         ▼
                                     modulos/ (reglas) ── integraciones/ (IFC, nubes, LLM, Excel, Revit)
                                                         │
                                                         ▼
                                          nexo-ia/estado/<obra>/*.json  (lo que cambia en obra)
 Dynamo / NexoAplicarVZ ◄── parametros_revit_*.json (P.U. vigente) ◄── integraciones/revit/puente.py
```

---

## 1. Arrancar y qué pasa al arrancar

```bash
python -m nexo.bootstrap                                   # modo local: todos escriben
NEXO_INGENIEROS="ana:123,luis:456" python -m nexo.bootstrap # con roles
```

1. **`nexo/__init__.py`** agrega `nexo-ia/` al `sys.path`. Así `from nexo_ia import costos` sigue funcionando.
   - `nexo-ia/nexo_ia/*.py` son **alias de una línea**: `sys.modules[__name__] = <módulo real en nexo/>`.
   - No hay código duplicado: si editas, edita en `nexo/`.
2. **`nexo/bootstrap.py → main()`** llama a `nexo/api/http.py → main()`.
3. **`main()`** hace lo siguiente:
   - `D.listar()` busca las obras disponibles (sección 4);
   - por cada obra corre `auditoria()` una vez; la primera vez entrena el ML (≈ segundos);
   - lanza un hilo que precalcula la geometría de referencia del dron;
   - levanta `ThreadingHTTPServer` en `127.0.0.1:8770`, con un hilo por petición.

Variables de entorno, todas opcionales:

| Variable | Para qué |
|---|---|
| `NEXO_INGENIEROS="ana:clave,…"` | Claves de ingeniero; sin clave = lector |
| `NEXO_TOKEN` | Clave de ingeniero «equipo» (forma antigua) |
| `NEXO_SOLO_LECTURA=1` | Nadie escribe |
| `NEXO_TOKEN_ADMIN` | Para publicar versiones del modelo por zip |
| `NEXO_ESTADO`, `NEXO_MODELOS`, `NEXO_REPO` | Dónde están el estado, los modelos y el repo |
| `NEXO_HOST`, `NEXO_PUERTO` | Dónde escucha (`0.0.0.0` para la red) |
| `NEXO_LLM` + claves del proveedor | IA generativa opcional; sin ella se usan plantillas |

---

## 2. Recorrido de UNA petición (lo más importante de entender)

Ejemplo: el panel pide `GET /api/ia/costos?corte=2027-06-30`.

```
Manejador.do_GET
  └─ con_vista(self._get)                          ← nexo/api/http.py
       1. elegir_modelo(q)      → D.usar(obra)          contextvar: «qué obra» para ESTA petición
       2. version_en_vista()    → ¿qué versión ve?
            cookie nexo_vista=<enlace> → esa versión compartida
            rol lector              → la última versión compartida
            rol ingeniero           → None (el borrador vivo)
       3. with versiones.vista(v):                     contextvars para ESTA petición:
            D.simulando(v.registros)                     registros de la versión
            escaneo._ultimo_sim = v.escaneo              vuelo de la versión
            escaneo._nube_sim   = avances/<n>.nube.npz   nube de la versión
            PV.fijar(v.precios)                          P.U. de la versión
       4. _get() → ruta "/api/ia/costos" → costos.resumen(...)     ← módulo de reglas
       5. _enviar(200, json)  (gzip si conviene)
```

**El patrón clave son los contextvars.** Un `contextvars.ContextVar` es una «variable global por petición»: cada hilo ve su propio valor. Gracias a eso:
- **Los módulos no reciben parámetros de obra, versión ni precios.** Llaman a `D.leer_registros()`, `D.partidas()`, `escaneo.ultimo()` y reciben lo que corresponde a esa petición.
- **Tres funciones reutilizan el mismo mecanismo**, sin código extra en costos, auditoría ni dron:
  - la simulación paso a paso: `D.simulando` con registros inventados, y nada se escribe;
  - la vista de una versión compartida;
  - la vista del lector.

| Contextvar | Dónde vive | Lo fija | Lo leen |
|---|---|---|---|
| modelo activo | `proyectos/infraestructura/repositorio_archivos.py` (`usar`, `actual`) | `elegir_modelo` | todo |
| `_reg_sim` (registros forzados) | mismo archivo (`simulando`, `leer_registros`) | simulación y vista | costos, auditoría, panel |
| `_ultimo_sim`, `_nube_sim` | `evidencia_bim/aplicacion/escaneo.py` | simulación y vista | dron, costos, auditoría D01/D02 |
| `_fijado` (precios) | `presupuestos/aplicacion/precios_vigentes.py` | vista | `D.partidas()`, `D.datos_base()` |
| `_vista` | `avances/aplicacion/versiones.py` | vista | `exigir_escritura` (bloquea), cachés |

**Escribir**: todo `POST` que modifica algo llama primero a `self.exigir_escritura()`. Falla con 403 si:
- eres lector;
- estás mirando una versión compartida;
- el servidor está en `SOLO_LECTURA`.

Esa función es **el único control de permisos**. Que la interfaz oculte botones es solo comodidad.

---

## 3. Mapa de carpetas, archivo por archivo

### `nexo/api/` · el portero (HTTP)
| Archivo | Qué hace |
|---|---|
| `http.py` | Servidor completo. `Manejador._get` y `_post` son un `if/elif` por ruta. Además: roles (`quien`, `puede_escribir`, `exigir_escritura`), vista de versiones (`version_en_vista`, `con_vista`), cachés (`cacheado` guarda bytes y gzip por obra; `auditoria()` guarda el resultado por clave), límite por IP (`limitar`), publicación de versiones del modelo (`publicar`) y `datos_actuales()`, que arma `/api/datos` igual que el complemento |

**Regla:** `http.py` no calcula negocio. Recibe, valida permisos, llama a un módulo y responde.

### `nexo/modulos/` · las reglas de la obra (organizado por tema)

**`proyectos/` · qué obra y versión del modelo, y dónde se guarda**
- `infraestructura/repositorio_archivos.py`, el corazón de los datos, importado en todos lados como `D`:
  - `Modelo`: una versión publicada; lee sus 6 archivos (sección 4) y calcula `huellas` (sha256).
  - `listar()`, `obtener()`, `usar()`, `actual()`: catálogo de obras y versiones; la elegida va en el contextvar.
  - `partidas()` y `datos_base()`: **con el P.U. vigente aplicado**. `actual().partidas` es el contrato puro.
  - `elementos()`, `cronograma()`, `geometria_bytes()`, `apu()`.
  - `leer_registros()`, `ruta_registros()`, `parsear()`: el avance (formato en la sección 5).
  - `candado(nombre)`: `threading.Lock` por (obra, uso).
  - `simulando`: contextmanager que fuerza los registros.

**`avances/` · lo que se ejecuta en obra**
- `dominio/reglas.py → aplicar()`: valida un lote de metrado contra el contrato. Es puro, copia de las reglas del C# del complemento: no superar el saldo, partida válida para ese elemento, fecha válida.
- `aplicacion/registrar.py → ejecutar()`: caso de uso de registrar. Aplica idempotencia (`request_id`: si llega dos veces, no duplica) y es atómico: si una fila falla, no se guarda nada.
- `infraestructura/repositorio_archivos.py → RegistrosJSON`: lee y escribe `registros.json` reemplazando el archivo completo.
- `aplicacion/parte_diario.py`: texto libre («vaciamos columnas del 2do piso lado A») → metrado por elemento.
  - Primero reglas (`normalizar`, `interpretar_reglas`) y luego el LLM opcional.
  - `resolver()` lo traduce a elementos y cantidades.
  - Si no entiende, `_sugerir()` propone frases.
- `aplicacion/consultas_chat.py`: preguntas del chat («¿cuánto llevamos valorizado?»). La respuesta es **determinista** con `costos.resumen()`; el LLM no pone números.
- `aplicacion/versiones.py`: **control de versiones del avance** (sección 7).

**`valorizaciones/` · el dinero**
- `aplicacion/consultas.py` (alias `costos`). Las mismas fórmulas que el panel:
  - `pu`, `bac` (presupuesto CD), `ev` (valorizado), `pv` (programado según cronograma, días laborables sin feriados), `spi`;
  - `valorizacion(cd)` → GG, UT, subtotal, IGV, bruta;
  - `por_capitulo`;
  - `dron()`: confirmado / en riesgo / por valorizar;
  - `resumen()`: todo junto; lo usan la tarjeta, el chat, el export y las versiones;
  - `desde_modelo()`: cuánto del CD sale de elementos de Revit;
  - `cambio_version()`: CD de contrato entre dos versiones del modelo.

**`presupuestos/` · precios**
- `dominio/objetos_valor.py`: números seguros (Decimal, sin NaN) y `Cotizacion`.
- `dominio/reglas.py` (Liz):
  - `cotizar()`: un precio nuevo de un recurso (p. ej. acero) recalcula el P.U. de cada partida que lo usa en su APU;
  - `comparar()`: diferencia entre dos presupuestos, separada en cantidad, precio, altas, bajas y redondeo.
- `aplicacion/casos_uso/`: `actualizar_cotizacion`, `comparar_versiones`.
- `infraestructura/catalogo_archivos.py`: lee el Excel del presupuesto (Presupuesto, APU, Recursos). Solo archivos autorizados.
- `infraestructura/repositorio_archivos.py → RevisionesJSON`: guarda cotizaciones como «Propuesta, no aprobada».
- `aplicacion/precios_vigentes.py`: **aprobación de precios → P.U. vigente** (sección 8).

**`evidencia_bim/` · el dron (Scan-vs-BIM)**
- `aplicacion/escaneo.py → procesar(nube)`:
  1. alinea la nube con el modelo (ICP);
  2. mide cada elemento (cobertura de su superficie, visibilidad desde las cámaras);
  3. le da un estado: construido, inferido, dudoso, no construido o no observable;
  4. **propone** metrado y **alerta** de lo registrado que no se ve.

  Guarda `escaneo_ultimo.json`, `escaneo_nube.npz` y el historial.
- `aplicacion/sintetico.py`: genera una nube falsa desde el modelo, con verdad conocida, para probar.
- `aplicacion/simulacion.py`: los 7 pasos de «Simular paso a paso» (no guarda) y `etapas()` (la obra construyéndose).
- `dominio/reglas.py`: «observado no es aprobado».

**`auditoria/` · hallazgos antes de cerrar la valorización**
- `aplicacion/analizar.py → auditar()`: reglas deterministas. Cada hallazgo trae evidencia e impacto en S/.

| Regla | Qué detecta |
|---|---|
| R01 | Solapes de concreto |
| R02 | f'c del tipo ≠ f'c del material |
| R03 | Sin material |
| R04 | Mayor metrado |
| R05 | Secuencia constructiva |
| R06 | Coherencia de P.U. |
| D01 | Registrado y no visto por el dron |
| D02 | Construido sin soporte visible |

- `aplicacion/narrar.py`: redacta el hallazgo para el expediente (LLM o plantilla).
- `dominio/verificador.py`: antialucinación. Todo número que escriba el LLM debe existir en la evidencia.

### `nexo/integraciones/` · lo de afuera (formatos y servicios)
| Archivo | Qué hace |
|---|---|
| `revit/puente.py` | **Único que conoce los formatos del complemento de Revit** (sección 9) |
| `ifc/modelo.py` | Lee el `.ifc` (si está ifcopenshell) para georreferenciar la nube del dron (UTM → modelo) |
| `nubes_puntos/archivos.py` | Lee y escribe `.ply`, `.las`, `.xyz` solo con numpy; submuestreo por vóxel |
| `ia/llm.py` | Cliente LLM con varios proveedores; salida JSON validada; sin proveedor, `disponible() = False` |
| `ia/clasificador.py` | ML: segunda opinión geométrica sobre la clasificación de cada elemento |
| `excel/exportar.py` | Zip para Power BI (CSV en estrella + medidas DAX) |

### `nexo/plataforma/` · utilidades transversales
- `persistencia/archivos.py → escribir_json()`: escritura atómica: escribe un `.tmp` y luego `os.replace`. Nunca deja un archivo a medias.
- `observabilidad/bitacora.py`: `bitacora_ia.jsonl`, donde **cada evento es una línea y nunca se borra**: registro, escaneo, decisión, compartir, aprobar precios, importar de Revit. `decisiones()` da la última decisión humana por hallazgo.

### `nexo/web/` · lo que corre en el navegador
- `nexo_ia.js`: se **inyecta** en el panel original (`panel_html()` agrega el `<script>`); el `index.html` de tus compañeras no se toca.
  - **Engancha** las funciones del panel con `envolver("pValorizaciones", extra)`: cuando el panel pinta una página, se pinta también lo nuestro.
  - `slot()` crea tarjetas dentro de las páginas.
  - Secciones: auditor (Control), parte diario y dron (Parte), costos, semáforo y precios (Valorizaciones), trazabilidad y versiones (Configuración), simulación, visor 3D WebGL (`crearVisor`), barra de rol y «Compartir cambios».
- `cotizaciones.js` (Liz): tarjeta «Cotizaciones y variaciones».

### Fuera de `nexo/`
| Ruta | Qué es | ¿Se toca? |
|---|---|---|
| `nexo-ia/nexo_ia/*.py` | Alias de compatibilidad | No hace falta |
| `nexo-ia/servidor.py` | Arranque antiguo (`python nexo-ia/servidor.py`) | No |
| `nexo-ia/pruebas/` | Pruebas de IA, costos, escaneo y humo | Sí |
| `nexo-ia/estado/<obra>/` | **Los datos vivos** (sección 6) | Solo el programa |
| `tests/` | Pruebas de integración HTTP | Sí |
| `1_Panel/`, `2_Complemento_Revit/`, `3_Modelo_y_parametros/` | Del equipo civil | **No**, solo se leen |

---

## 4. De dónde salen los datos del modelo

`repositorio_archivos.py → _modelo_del_repo()` arma la obra con estos archivos del repo:

| Clave | Archivo | Lo genera | Contiene |
|---|---|---|---|
| `instantanea` | `5_Documentacion/Compartir/NEXO_OBRA_solo_lectura.html` | `1_Panel/armar_instantanea.py` con Revit abierto | `window.NEXO_SNAPSHOT`: datos (partidas, elementos, capítulos, pie) + **geometría 3D** |
| `cronograma` | `1_Panel/datos/nexo_no_datos.json` | `cronograma_nexo.py` | Actividades, fechas, periodos, PV, feriados |
| `metrados` | `3_Modelo_y_parametros/metrados_<m>.json` | `NexoMetrados` (Revit) | Volúmenes y áreas medidos del modelo |
| `auditoria` | `3_Modelo_y_parametros/auditoria_<m>.json` | `NexoMetrados` | Solapes, materiales |
| `parametros` | `3_Modelo_y_parametros/parametros_revit_<m>.json` | `cronograma_nexo.py` | Lo que se escribe en Revit (`VZ_`): paquete, sector, partida, fecha, metrados, montos |
| `presupuesto` | `5_Documentacion/Presupuesto_…_v4.xlsx` | S10 / equipo | APU y recursos |
| `registros_iniciales` | `3_Modelo_y_parametros/registros_<m>.json` | Panel en Revit | Avance de partida; se copia **una vez** a `estado/` |

- **Huella:** `Modelo.huellas` hace sha256 de cada archivo y deriva `version_datos`. Si Revit reexporta algo, la huella cambia y las cachés se recalculan solas.
- **Versiones del modelo:** cada versión publicada (zip con `modelo.json`) vive en `nexo-ia/modelos/<obra>/<versión>/` y es **inmutable**. Se elige con el selector de la cabecera (cookie `nexo_modelo` / `nexo_version`).

---

## 5. Formato del avance (registros)

Es el mismo formato que el complemento de Revit (`registros_<modelo>.json`):

```json
{
  "elementos": {
    "387314": { "registro": "2027-01-27|04.04.01|0.3811;2027-01-28|04.04.01|0.3811;", "obs": "" }
  },
  "global": "2027-02-01|01.01|120;",
  "_solicitudes": { "<request_id>": { "huella": "…", "respuesta": { … } } }
}
```

- **La clave** es el **ElementId de Revit**.
- **`registro`** es una cadena `fecha|partida|cantidad;` repetida. `D.parsear()` la convierte en tuplas.
- **`global`** son partidas que no pertenecen a un elemento (trazo, movimiento de tierras, etc.).
- **`_solicitudes`** son los recibos de idempotencia (los usa `registrar.py`).
- **Valorizado:** `EV = Σ cantidad × P.U. vigente`, ver `costos.movimientos()` y `costos.ev()`.

---

## 6. Qué hay en `nexo-ia/estado/<obra>/` (los datos vivos)

```
registros.json          borrador del avance (lo editan los ingenieros)
bitacora_ia.jsonl       historial de todo (solo se agrega)
escaneo_ultimo.json     último vuelo procesado (estado de cada elemento, propuestas, alertas)
escaneo_nube.npz        nube alineada del visor
escaneos/*.json         historial de vuelos (resumen)
nube_simulada.ply       última nube sintética
cotizaciones/<id>.json  cotizaciones propuestas (Liz), no aprobadas
precios/<n>.json        versiones de precios aprobadas  + indice.json
avances/<n>.json        versiones de avance compartidas + <n>.nube.npz + indice.json
cache/                  ML entrenado, instantánea parseada, narraciones
```

- **Respaldo:** basta con copiar esta carpeta.
- **Para probar sin tocarla:** `NEXO_ESTADO=/tmp/x`, que es lo que hacen todas las pruebas.

---

## 7. Versiones de avance y «Compartir cambios» (`avances/aplicacion/versiones.py`)

Funciona como git:

| git | NEXO |
|---|---|
| working copy | **borrador**: `registros.json`, `escaneo_ultimo.json`, decisiones, precios vigentes |
| commit | **versión N**: `avances/N.json`, inmutable |
| hash del commit | `hash = sha256(contenido + hash_anterior)`, en cadena |
| `git diff` | `diferencia(a, b)` |
| link a un commit | `/v/<enlace>`, con un código aleatorio de 12 caracteres |

Funciones:
- **`foto()`**: lo que se versiona.
- **`compartir(autor, nota)`**:
  1. calcula la diferencia con N−1 (rechaza si no hay cambios);
  2. copia la nube si cambió;
  3. guarda `resumen` (costos al momento), `cambios`, `hash` y `enlace`;
  4. lo anota en la bitácora.
- **`diferencia(a, b)`**:
  - elementos nuevos, cambiados o quitados;
  - Δ cantidad por partida;
  - Δ valorizado CD y bruto, SPI antes y después;
  - del dron: elementos construidos nuevos y alertas nuevas o resueltas;
  - hallazgos revisados;
  - precios: versión antes → después.

  Cada lado se calcula **con sus propios P.U.**
- **`vista(v)`**: el contextmanager de la sección 2.
- **`verificar_cadena()`**: recalcula hashes. Si alguien editó un JSON a mano, lo marca.

Rutas:
- `POST /api/avance/compartir`
- `GET /api/avance/versiones`
- `GET /api/avance/versiones/<n>`
- `GET /api/avance/pendiente`
- `GET /api/avance/comparar?a=&b=`
- `GET /v/<enlace>`
- `/salir`

**Roles** (`http.py → quien()`):
- cookie `nexo_token` que coincide con una clave de `NEXO_INGENIEROS` → **ingeniero (nombre)**;
- si no → **lector**, que ve la última versión compartida;
- sin claves configuradas → todos son ingenieros (modo local).

---

## 8. Precios unitarios vigentes (`presupuestos/aplicacion/precios_vigentes.py`)

```
P.U. contrato (modelo publicado)  +  aprobaciones (precios/1.json, 2.json …)  =  P.U. vigente
```

Flujo:
1. **Cotización** (Liz): en «Cotizaciones y variaciones», precio de un recurso → `cotizar()` recalcula el P.U. de las partidas que lo usan → «Guardar» crea `cotizaciones/<id>.json` como **Propuesta, no aprobada**. No cambia nada todavía.
2. **Aprobación**: en Valorizaciones › «Precios unitarios vigentes», un ingeniero pulsa **Aprobar**:
   - `POST /api/precios/aprobar {revision}` → `aprobar()` crea `precios/N.json`;
   - guarda quién, cuándo, nota, origen (cotización, recurso, fuente), P.U. antes → después y Δ del presupuesto;
   - lleva hash encadenado;
   - no se puede aprobar dos veces la misma cotización.

   También acepta `{cambios: [{item, pu}]}` manuales.
3. **Efecto inmediato en todo el sistema**, porque `D.partidas()` y `D.datos_base()` aplican el P.U. vigente:
   - **dashboard**: `/api/datos` trae `pu` (vigente) y `pu_contrato`. El panel recalcula presupuesto, valorizado y capítulos solo;
   - costos de la IA, chat, export Power BI y auditoría;
   - la próxima versión de avance compartida dice «Precios unitarios: versión 0 → 1».

   Las versiones anteriores siguen mostrando sus precios.
4. **Revit**: `⬇ Paquete para Revit` (sección 9).

**No cambia retroactivamente:**
- los documentos de valorización ya emitidos en el panel, que congelan su P.U. (arreglo de Liz);
- `cambio_version()`, que compara **contrato vs. contrato** entre versiones del modelo, sin mezclar precios aprobados.

---

## 9. El puente con Revit (`integraciones/revit/puente.py`)

NEXO **nunca abre un `.rvt` ni modifica el complemento**. Intercambia los mismos archivos que ya usan Revit y Dynamo:

| Dirección | Qué | Cómo |
|---|---|---|
| NEXO → Revit, **precios** | `parametros_revit_<m>.json` con el P.U. vigente y `monto_*` recalculados | `parametros_revit()`. Para no meter redondeos donde no cambió nada: `monto nuevo = monto original + metrado × ΔP.U.` (`CLASE_A_MONTO`: el ladrillo suma en acero y el muro en concreto, como lo arma `cronograma_nexo.py`). Sin aprobaciones devuelve el archivo idéntico (hay prueba) |
| | Zip con ese JSON + `aplicar.json` + `LEEME.txt` | `GET /api/revit/paquete.zip`. En Revit: Dynamo `Cargar_Parametros_NEXO_NO.dyn` con `IN[0]` = el JSON (se puede repetir), o `NexoAplicarVZ` con `aplicar.json`. Actualiza **`VZ_Monto_Contractual`** de cada elemento |
| NEXO → Revit, **avance** | `registros_<m>.json` de una versión compartida | `GET /api/registros.json?avance=N` (Configuración › Versiones › ⬇ Revit). Se copia junto a los datos del complemento y el panel dentro de Revit muestra ese avance. El avance **no** se escribe en el modelo, por diseño del equipo |
| Revit → NEXO, **avance** | Lo que se registró en el panel abierto desde Revit | `POST /api/revit/importar-avance {registros}` muestra la diferencia; con `aplicar: true` (ingeniero) reemplaza el borrador y conserva los recibos de idempotencia. En la interfaz está en Configuración › Versiones, con un selector de archivo |
| Control | Elementos con avance cuyo ElementId ya no existe en el modelo | `huerfanos()`, en `GET /api/revit/resumen`. La tarjeta de precios muestra el aviso «⚠ N elementos…» |

---

## 10. Fórmulas (las mismas que el panel)

```
r2(x)          = round(x + signo·1e-9, 2)
BAC (CD)       = r2( Σ r2(metrado_contrato × P.U.) )
EV (valorizado)= Σ cantidad_registrada × P.U.                 hasta el corte
PV (programado)= Σ monto_actividad × días_laborables_transcurridos / duración   (lun–sáb, sin feriados)
SPI            = EV / PV            (≥1 a tiempo · ≥0.9 atención · <0.9 atrasado)
Valorización   : GG = r2(cd·0.12) · UT = r2(cd·0.08) · sub = cd+GG+UT · IGV = r2(sub·0.18) · bruta = sub+IGV
Neto recomendado = EV − en riesgo (dron) − hallazgos aceptados
```

`test_costos.py` compara el PV con el del panel, al céntimo.

---

## 11. Rutas de la API (resumen)

| Método y ruta | Quién | Qué |
|---|---|---|
| `GET /` | todos | Panel con nuestra capa inyectada |
| `GET /api/datos`, `/api/geometria` | todos | Lo mismo que el complemento de Revit (datos con P.U. vigente) |
| `POST /api/metrado` | ingeniero (o `simular: true`) | Registrar avance |
| `GET /api/ia/costos?corte=` | todos | Costos y presupuesto completos |
| `POST /api/ia/parte` | todos (registrar: ingeniero) | Chat: pregunta de costos o parte diario |
| `GET /api/ia/auditoria`, `POST /api/ia/decision` | todos / ingeniero | Hallazgos y aceptar o descartar |
| `POST /api/ia/escaneo/subir`, `/demo` | ingeniero | Procesar nube real o sintética |
| `GET /api/ia/escaneo`, `/nube.bin`, `/historial` | todos | Resultado del dron y visor |
| `POST /api/ia/simulacion`, `GET /api/ia/simulacion/etapas` | todos | Simulación sin guardar |
| `GET /api/ia/export/powerbi.zip` | todos | Power BI |
| `POST /api/presupuestos/cotizar`, `/confirmar` | todos / ingeniero | Cotización (Liz) |
| `GET /api/precios`, `POST /api/precios/aprobar` | todos / ingeniero | Precios vigentes |
| `GET /api/revit/paquete.zip`, `/parametros.json`, `/resumen` | todos | Puente con Revit |
| `POST /api/revit/importar-avance` | ver: todos · aplicar: ingeniero | Avance desde Revit |
| `POST /api/avance/compartir`, `GET /api/avance/*`, `GET /v/<enlace>` | ingeniero / todos | Versiones de avance |
| `GET /entrar?token=`, `/salir` | — | Entrar como ingeniero o salir de una vista |

---

## 12. Pruebas

```bash
python -m unittest discover -s tests -v        # integración HTTP: DDD, roles, versiones, precios, Revit
python nexo-ia/pruebas/test_ia.py              # parte diario, chat, auditor, publicar versiones
python nexo-ia/pruebas/test_costos.py          # fórmulas vs panel, simulación no escribe, Power BI
python nexo-ia/pruebas/test_escaneo.py         # ICP y escaneo sintético
python nexo-ia/pruebas/humo_demo.py --rapido   # la demo completa por HTTP
```

Todas usan un `estado/` temporal: **nunca tocan tus datos**.

---

## 13. Recetas: «quiero cambiar X, ¿dónde toco?»

| Quiero… | Toco |
|---|---|
| Una ruta nueva | `nexo/api/http.py`: un `elif ruta == …` en `_get` o `_post`; si escribe, `self.exigir_escritura()` primero. La lógica va en un módulo, no ahí |
| Una regla de auditoría | `auditoria/aplicacion/analizar.py`: una función `rXX_…` que devuelva `hallazgo(...)`, agregada a `REGLAS`; plantilla en `narrar.py` |
| Cambiar una fórmula de costos | `valorizaciones/aplicacion/consultas.py`, y luego `test_costos.py` para comprobar que sigue igual al panel |
| Que el chat entienda otra frase | `avances/aplicacion/parte_diario.py` (`normalizar`, `PAL_CLASE`) + un caso en `nexo-ia/pruebas/casos_parte_diario.json` |
| Otra tarjeta en una página | `nexo/web/nexo_ia.js`: una función `pintarX()` con `slot("pagina", "id", html)` y agregarla en `envolver(...)` |
| Guardar algo nuevo | `estado/<obra>/` con `escribir_json` (atómico), bajo `D.candado("nombre")`, más una línea en la bitácora |
| Un formato nuevo de Revit | Solo en `integraciones/revit/puente.py` |

---

## 14. Límites conocidos (decirlos con honestidad)

- **Un solo proceso.** Los candados no sirven entre dos servidores sobre el mismo `estado/`.
- **El enlace compartido usa la dirección con que se abrió el panel.** Para compartirlo en red hay que arrancar con `NEXO_HOST=0.0.0.0` y abrir por IP.
- **Dron:** las métricas son con nubes sintéticas, no con vuelos reales. Solo propone concreto. Observado ≠ aprobado.
- **Revit:** el paquete de precios se aplica a mano (Dynamo o NexoAplicarVZ). El avance desde Revit se importa subiendo el archivo; no hay sincronización automática.
- **Valorizaciones del panel:** se guardan en el navegador (`localStorage`), no en el servidor. La versión de avance guarda el resumen de costos que calcula el servidor.
