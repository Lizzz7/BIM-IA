# BIMbo · BIM + IA para revisión de costos

Integración progresiva de `claude/modular` y BIM2, con aportes seleccionados de
`features/liz`. Monolito modular DDD; **sin migraciones de base de datos**.
Se mantienen los archivos JSON/JSONL y las exportaciones existentes.

## Integración lista para incorporar otra obra

Se combinan el `dev` con LLM/BIMbo y `features/desafio-3` con importación
multiproyecto. Se conservan el robot, el chat flotante, el panorama, los roles,
los enlaces y el visor dentro del mismo programa. El código y las variables
`nexo/`, `nexo_ia` y `NEXO_*` mantienen sus nombres por compatibilidad.

Guía para quien incorpore el siguiente proyecto:
[docs/INTEGRACION_BIMBO_MULTIPROYECTO.md](docs/INTEGRACION_BIMBO_MULTIPROYECTO.md).
No se introduce base de datos ni se debe promover a `main` antes de validar esa obra.

## Abrir el proyecto

Desde la raíz, Python 3.10 o superior:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r nexo-ia\requirements.txt
.\.venv\Scripts\python.exe -m nexo.bootstrap
```

En macOS/Linux, desde la raíz:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r nexo-ia/requirements.txt
.venv/bin/python -m nexo.bootstrap
```

Abre **http://127.0.0.1:8770/**. Si el complemento de Revit ocupa ese puerto,
define `NEXO_PUERTO=8771` antes de arrancar (`$env:NEXO_PUERTO="8771"` en PowerShell).
El comando anterior `python nexo-ia/servidor.py` sigue siendo compatible.

## Importar otra obra: IFC, CSV o JSON

Pulsa **＋ Importar proyecto** en la cabecera del mismo panel:

1. Crea una obra o selecciona una obra importada.
2. Carga sus archivos y selecciona la fecha de inicio.
3. Para CSV, elige presupuesto, elementos o vínculos; revisa el mapeo de columnas.
4. Pulsa **Validar y previsualizar** y revisa errores, advertencias y fuentes.
5. Confirma. La obra aparece en el selector existente, sin editar código.

Admite **IFC + presupuesto CSV**, **JSON neutral** y **CSV sin BIM**.
El asistente incluye plantillas descargables. JSON no significa cualquier esquema:
consulta [docs/IMPORTACIONES.md](docs/IMPORTACIONES.md) y
los [ejemplos](docs/ejemplos_importacion/).

No se añade SQLite ni otro servicio de base de datos. Se conservan originales,
hashes y versiones JSON inmutables en `NEXO_MODELOS`; los avances siguen en
`NEXO_ESTADO/<proyecto_id>/`. Las obras anteriores y sus adaptadores se conservan.
Los elementos IFC **no se vinculan automáticamente a partidas por nombre**:
esa relación debe suministrarse explícitamente. Sin presupuesto no hay valorización;
sin cronograma no se presenta SPI; el flujo heredado de dron sigue disponible para
las obras compatibles, no se activa con supuestos en las nuevas importaciones.

## Nuevo proyecto: Desafío 3

**NEXO ayuda a minimizar errores de cantidades y costos, automatizar revisiones y
tomar decisiones mejor sustentadas.** El proyecto anterior se conserva.

Abre **http://127.0.0.1:8770/** y elige **Desafío 3** en el selector **Modelo**.
**Es el mismo programa, interfaz, navegación y visor del proyecto anterior.**
No hay una segunda aplicación ni un enlace flotante.

1. Selecciona V01 o V02 y revisa el presupuesto **del alcance académico**.
2. Revisa los nueve registros: duplicidad, partida ausente, unidad, precio y parcial.
3. En **Control**, pulsa **Ver elemento** para abrir el detalle del visor con fórmulas y fuentes.
4. En **Partidas**, registra metrados con el formulario original; el **Parte diario** muestra esos registros.
5. En **Valorizaciones**, compara cantidades, precios y reclasificaciones V01/V02.
6. Conserva decisiones en **Control** y usa **Compartir cambios** para publicar al cliente.
7. En **Inicio/Configuración**, descarga el sustento completo.

Frontend existente en `1_Panel/` y extensiones en `nexo/web/`; backend modular en `nexo/`.
La separación es de responsabilidades, **no de experiencia de usuario**.
El visor reconstruye 200 elementos estructurales con huecos de losa; las otras
320 muestras no tienen coordenadas y se consultan por partida/detalle, sin ubicaciones inventadas.
Los nueve originales están en `desafio_3/`; no se genera extracción TXT.
Se contrastan todas las filas de tablas solapadas CSV/Excel/JSON antes de calcular.
Un conflicto entre fuentes bloquea el procesamiento.

Sin claves configuradas sigue el modo local de ingeniero. Para probar ambos roles:

```powershell
$env:NEXO_INGENIEROS = "ingeniera:CLAVE_LOCAL_NO_REUTILIZADA"
.\.venv\Scripts\python.exe -m nexo.bootstrap
```

En macOS/Linux:

```bash
NEXO_INGENIEROS='ingeniera:CLAVE_LOCAL_NO_REUTILIZADA' .venv/bin/python -m nexo.bootstrap
```

Entra por `/entrar?token=CLAVE_LOCAL_NO_REUTILIZADA` y después abre el nuevo proyecto.
El cliente abre `/`, selecciona **Desafío 3** en otra sesión sin clave y solo ve
la última publicación. Si no existe, no recibe el borrador por las rutas de
datos ni geometría. `/proyectos/desafio-3` se conserva únicamente como redirección
al panel original. Cambiar proyecto o versión recarga ese mismo panel.

Estado aislado en `.nexo-local/desafio-3/`, configurable con `NEXO_ESTADO_DESAFIO`.
No se migra ni se reutiliza el estado del edificio anterior.

Guía de arquitectura, alcance, métricas, fuentes y límites:
[docs/DESAFIO_3.md](docs/DESAFIO_3.md).

## Recorrido

1. **Inicio / Visor:** datos BIM exportados, sin Revit abierto.
2. **Parte diario:** texto asistido, consulta de costos y propuesta validable.
3. **Avance por dron:** cargar nube o generar caso **sintético**. IFC opcional para
   correspondencias y transformación de coordenadas. Historial y visor conservados.
4. **Control:** auditoría con evidencia, ML de clasificación y narración opcional.
5. **Valorizaciones:** costos y presupuesto, más **Cotizaciones y variaciones**:
   - Ingresar precio, unidad, fuente, fecha, IGV y alcance comparable.
   - Revisar qué recursos/APU y partidas cambian.
    - Guardar una revisión **propuesta**; el ingeniero puede aprobar precios vigentes
      en el flujo heredado, conservando el contractual. Esto no aprueba pagos.
   - Comparar versiones por cantidades, precios, altas, bajas y redondeos.
6. **Configuración:** trazabilidad y exportación Power BI.

No hay una pantalla protagonista de porcentajes arbitrarios. El APU se usa para
cotizaciones documentadas y explicación de variaciones.

## Arquitectura y compatibilidad

Ver [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md). El código canónico vive en
`nexo/`; las fachadas de `nexo-ia/nexo_ia/` conservan los imports históricos.
`nexo-ia/nexo_ia/ifc_modelo.py` y `7_Dron/nube_desde_ifc.py` siguen funcionando.

Los archivos originales de modelos y presupuestos se leen sin sobrescribirlos.
El estado sigue en `nexo-ia/estado/<obra>/` por defecto, configurable con
`NEXO_ESTADO`. Cotizaciones propuestas en `<estado>/<obra>/cotizaciones/`.
Los registros y recibos de idempotencia se guardan juntos mediante reemplazo
atómico de JSON. Los bloqueos son por proceso; múltiples escritores en procesos
distintos **no están soportados** por este almacenamiento.

Las valorizaciones siguen en el navegador, ahora con claves separadas por obra.
Los nuevos documentos conservan PU e indirectos. Las claves anteriores se
preservan, pero no se migran automáticamente; la compatibilidad no garantiza
congelación retroactiva de documentos antiguos. Los documentos y presupuestos
no deben confundirse con la aprobación de precios ni con las fotografías
compartidas incorporadas en `dev`. El desafío tiene su propia publicación de
resultados presupuestales; no registra esos resultados como avance ejecutado.

## Pruebas

Ejecutar cada script desde la raíz, con el Python del entorno:

```text
python -m unittest discover -s tests -v
python -m unittest discover -s tests -p "test_desafio_3*.py" -v
python nexo-ia/pruebas/test_ia.py
python nexo-ia/pruebas/test_costos.py
python nexo-ia/pruebas/test_escaneo.py
python nexo-ia/pruebas/humo_demo.py --rapido
```

La prueba IFC real se omite explícitamente si no defines
`NEXO_IFC_PRUEBA=/ruta/a/proyecto.ifc`; no hay IFC de prueba versionado.

Navegador opcional:

```text
python -m pip install playwright
python -m playwright install chromium
python tests/navegador_integracion.py
python tests/navegador_desafio.py
```

Las pruebas usan estado temporal. No borrar el estado de una obra para probar.
La regeneración del panel para el complemento sigue siendo
`python 1_Panel/armar_panel.py`.

## Límites importantes

- Los registros existentes son de prueba. Las métricas del escaneo son sintéticas;
  no prueban exactitud en vuelos reales.
- La nube sustenta una propuesta de concreto con cantidades del BIM: no mide
  acero oculto ni aprueba pagos. Observado e inferido se muestran por separado.
- Mala alineación declarada bloquea propuestas económicas. Se conserva el visor.
- Las cotizaciones solo comparan PEN y unidades compatibles. El alcance, flete,
  especificación y entrega requieren contraste humano.
- La explicación APU usa diferencias documentadas y conserva componentes no
  explicados; si faltan APU comparables, no inventa el recurso causante.
- LLM opcional: sin proveedor se usan plantillas/reglas, no generación real.
  Configuración y límites del flujo heredado en `nexo-ia/README.md`.
- El servidor es experimental. Exponerlo a Internet requiere revisión de
  autenticación, permisos, HTTPS, almacenamiento y límites de recursos.

Docker, si se utiliza, se construye desde **la raíz**:
`docker build -f nexo-ia/Dockerfile -t nexo .`.
No se incorpora ningún servicio de base de datos.
