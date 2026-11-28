# NEXO OBRA · BIM + IA para revisión de costos

Integración progresiva de `claude/modular` y BIM2, con aportes seleccionados de
`features/liz`. Monolito modular DDD; **sin migraciones de base de datos**.
Se mantienen los archivos JSON/JSONL y las exportaciones existentes.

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

## Nuevo proyecto: Desafío 3

**NEXO ayuda a minimizar errores de cantidades y costos, automatizar revisiones y
tomar decisiones mejor sustentadas.** El proyecto anterior se conserva.

Abre **http://127.0.0.1:8770/proyectos/desafio-3**, o usa el enlace del panel.

1. Selecciona V01 o V02 y revisa el presupuesto **del alcance académico**.
2. Revisa los nueve registros: duplicidad, partida ausente, unidad, precio y parcial.
3. Pulsa **Comprobar** para ir al elemento, fórmulas, variables, vanos y fuentes.
4. Compara cantidades, precios y reclasificaciones; el gráfico enlaza a las mediciones.
5. Conserva decisiones justificadas y publica una fotografía para el cliente.
6. Descarga el informe JSON con todas las mediciones y referencias.

Frontend separado en `frontend/`, backend modular en `nexo/`, mismo servidor.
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
El cliente abre `/proyectos/desafio-3` en otra sesión sin clave: solo ve la última
publicación; si no existe, no recibe el borrador. La opción «Cliente (vista previa)»
del ingeniero cambia la presentación, **no sus permisos**.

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
