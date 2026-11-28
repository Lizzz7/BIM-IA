# Entrega de integración: BIMbo + LLM + multiproyecto

## Qué reúne

- Base: `dev` en `3711fc6`, incluido el LLM previamente integrado y el rediseño BIMbo.
- Multiproyecto: `features/desafio-3` en `51c79aa`, incluidos los siete commits del desafío/importador.
- Rama de integración: `integration/bimbo-multiproyecto`.
- Destino de trabajo: `dev`. **No se promueve a `main` en esta entrega.**

Se conserva un solo servidor, panel, selector de proyectos y visor. La persistencia
sigue en archivos JSON/JSONL; no se incorpora SQLite ni otro servicio de base de datos.
Las configuraciones de proveedor y las fachadas históricas siguen siendo compatibles.
No se incluye todavía la obra nueva del compañero: este documento indica cómo incorporarla.

## Para el compañero que añadirá la obra

En un checkout limpio y actualizado:

```bash
git fetch origin
git switch dev
git pull --ff-only origin dev
git switch -c features/nuevo-proyecto
```

Si `git status` muestra cambios locales, consérvalos antes de cambiar de rama.
No utilices `reset --hard` ni descartes archivos para resolver diferencias LF/CRLF.

Desde la raíz, con Python 3.10 o superior:

```bash
python -m venv .venv
# Linux/macOS:
.venv/bin/python -m pip install -r nexo-ia/requirements.txt
.venv/bin/python -m nexo.bootstrap
```

En PowerShell, usa `.\.venv\Scripts\python.exe` en lugar de `.venv/bin/python`.
Abre `http://127.0.0.1:8770/`. Si Revit ocupa el puerto, establece
`NEXO_PUERTO=8771` en esa terminal antes del arranque.

### Caso A: IFC y presupuesto CSV

1. Pulsa **＋ Importar proyecto** y crea la obra.
2. Selecciona su fecha de inicio, el IFC y el CSV de presupuesto.
3. Revisa las columnas: código, descripción, unidad, cantidad y precio.
4. Si necesitas seguimiento por elemento, agrega un CSV de tipo **vinculos**:
   `elemento_id` = GUID IFC, `item` = código presupuestal, `metrado` = cantidad asignada.
5. Valida, revisa muestra/advertencias y confirma.

No hay cruce automático por nombre ni extracción contractual desde una malla.
Sin vínculos, la geometría puede verse y el avance puede registrarse globalmente
por partida. No se permite vincular una partida después de registrar avances globales
sin migrarlos primero: así no se reinterpretan los registros anteriores.

### Caso B: JSON o CSV sin BIM

Usa el contrato documentado en [IMPORTACIONES.md](IMPORTACIONES.md).
Hay plantillas en `docs/ejemplos_importacion/` y dentro del asistente.
El JSON es un formato neutral definido, no cualquier estructura JSON.
La aplicación no exige geometría ni IDs de Revit para gestionar partidas.

### Caso C: formato propio del compañero

Primero intenta mapear columnas o convertir los datos al contrato neutral. Si no basta:

1. Añade un lector en `nexo/integraciones/<formato>/`.
2. Regístralo mediante `nexo.bootstrap.importaciones()`.
3. Devuelve `partidas`, `elementos`, `vinculos` y `geometria` cuando existan;
   conserva fuentes y no rellenes cantidades o precios inventados.
4. Reutiliza la validación y confirmación de `modulos/importaciones/`.
5. Prueba con otra obra de control para demostrar que no quedó una ruta/nombre fijo.

No copies las condiciones `id == "desafio-3"` para cada obra nueva. Ese adaptador
es un caso académico específico; las obras regulares deben pasar por el importador.
Si las fórmulas del nuevo proyecto requieren otra capacidad, añádela en el módulo
de negocio correspondiente y documenta sus requisitos y pruebas.

## Qué cambió al resolver la integración

- Se conserva el tema BIMbo y sus ventanas, pero se usa el selector común de
  `proyectos.js`; no se crean dos selectores que compitan por las cookies.
- Las peticiones y descargas mantienen modelo/versión por pestaña. Cambiar de
  obra recarga el panel y no arrastra el historial de chat a la siguiente.
- El panorama identifica sus capacidades. Sin cronograma no muestra un programado
  de cero como si fuera una medición, ni calcula SPI o atraso.
- Sin reglas/evidencia de dron, la pestaña explica la ausencia. No ejecuta la
  simulación calibrada del edificio anterior sobre otra obra.
- El robot/chat está disponible también en Desafío 3. Su consulta usa la misma
  fotografía autorizada que el panorama, no los registros privados del ingeniero.
- Las consultas usan el cliente LLM y la verificación numérica existentes.
  El modelo redacta; los cálculos siguen siendo deterministas.
- En obras neutrales, las cantidades se ingresan explícitamente desde Partidas/visor.
  No se reutiliza el intérprete de avance calibrado para categorías Revit.
- Los lectores y versiones antiguas no reciben controles de escritura activos
  para obras importadas. El servidor también valida permisos; no depende de ocultar botones.
- Los tooltips de gráficos no reinterpretan etiquetas de datos como HTML ejecutable.

## LLM y usuarios

La configuración no cambia: `NEXO_LLM=plantilla` es el respaldo sin proveedor.
Se mantienen los proveedores existentes y sus variables:
`NEXO_LLM`, `NEXO_LLM_MODELO`, `OPENAI_API_KEY`/`OPENAI_BASE_URL`,
`OLLAMA_HOST`, las variables Watsonx o Anthropic según el proveedor elegido.
Usa un modelo realmente disponible y autorizado; no guardes claves en Git.
Ver `nexo-ia/README.md` y `nexo/integraciones/ia/llm.py`.

En local, sin claves de usuarios, se mantiene el modo ingeniero. Con
`NEXO_INGENIEROS`/`NEXO_TOKEN`, los demás son lectores y ven únicamente las
publicaciones de las obras nuevas. Se conservan los enlaces de avance del flujo
original y la publicación específica del desafío.

Las pruebas LLM usan respuestas simuladas. No acreditan conexión real ni calidad
de un proveedor externo: valida esa conexión por separado con autorización.

## Antes de promover a main

Comprueba sobre los archivos reales de la nueva obra:

- Código, unidades, cantidades, PU, indirectos y fecha de corte correctos.
- Totales reconciliados con la fuente y vínculos elemento–partida revisados.
- Segunda importación sin duplicar registros ni alterar versiones previas.
- Cambio entre obras y entre pestañas sin mezclar datos.
- Presupuesto y chat mostrando la obra y versión correctas.
- Lectores sin acceso al borrador y publicaciones conservadas tras nuevas importaciones.
- Funciones sin datos mostradas como no disponibles, no como resultados de cero.
- Flujo original, Desafío 3 e importación neutral funcionando.

Pruebas desde la raíz:

```text
python -m unittest discover -s tests -v
python nexo-ia/pruebas/test_ia.py
python nexo-ia/pruebas/test_costos.py
python nexo-ia/pruebas/test_escaneo.py
python nexo-ia/pruebas/humo_demo.py --rapido
python tests/navegador_integracion.py
python tests/navegador_desafio.py
python tests/navegador_importaciones.py
```

Para los navegadores instala `playwright` y `python -m playwright install chromium`.
Las pruebas usan estado temporal, no borran el de tus obras.
El workflow de GitHub incluye `dev` y la rama de integración.

Después: PR `features/nuevo-proyecto → dev`; revisar los resultados reales y
recién entonces PR `dev → main`.

## Operación y límites conservados

Los originales/versiones se guardan en `NEXO_MODELOS` y el estado mutable en
`NEXO_ESTADO`. Respalda ambos, más los documentos de valorización del navegador.
Si se publica mediante un contenedor, `/data` requiere volumen persistente.
Guardar en archivos es para desarrollo/uso local y un proceso escritor:
no garantiza múltiples instancias concurrentes.

El servidor continúa siendo experimental. No basta con generar un link para
considerarlo listo para Internet: requiere revisar HTTPS, autenticación,
permisos, almacenamiento y límites de recursos.
