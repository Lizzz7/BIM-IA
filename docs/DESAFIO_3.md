# Desafío 3: cantidades y costos verificables

## Propósito y dolor

NEXO ayuda a minimizar errores de cantidades y costos, automatizar revisiones y
tomar decisiones mejor sustentadas. No garantiza ahorros, seguridad estructural,
rentabilidad ni ventas inmobiliarias.

| Usuario | Dolor | Respuesta implementada |
|---|---|---|
| Ingeniero | Cruzar archivos, recalcular y justificar | Validaciones, reglas explícitas, detalle por elemento y fuentes |
| Cliente | No entender qué cambió ni cuánto implica | Resumen económico, gráfico de variaciones y publicación solo lectura |
| Equipo de costos | Unidades, precios y parciales inconsistentes | Auditoría V01 sin modificar originales |
| Constructora/inmobiliaria | Incertidumbre sobre cambios del alcance | Comparación reconciliada y versiones publicadas |

### Árbol de problemas

```text
Información fragmentada + criterios implícitos + cambios sin vincular
                              ↓
Revisión de cantidades y costos difícil de verificar
                              ↓
Reprocesos, decisiones tardías y riesgo de deterioro del margen
```

La solución actúa sobre las causas: una entrada normalizada, reglas explícitas,
relaciones entre elementos, auditoría y publicación de resultados comprobables.
Un precio menor no implica mejor alternativa ni autoriza reducir calidad.

## Arquitectura real de esta entrega

```text
1_Panel/index.html              MISMA interfaz BIMbo y visor WebGL
nexo/web/proyectos.js            selector compartido y reintentos del registro
nexo/web/proyecto_desafio.js     servicios oficiales dentro de las páginas existentes
    ↓ HTTP
nexo/api/http.py                 rutas comunes y panel original
nexo/api/desafio_panel.py        puente al contrato de datos y geometría del panel
nexo/api/desafio.py              permisos y acciones del desafío
    ↓ composición
nexo/bootstrap.py               selecciona adaptador y caso de uso
    ↓
proyectos/aplicacion/desafio.py  orquesta lectura, cálculo, auditoría y comparación
    ↓
presupuestos/dominio/
    proyecto_parametrico.py      reglas puras: Decimal, metrados, economía, auditoría
    ↑ datos normalizados
integraciones/desafio_3/
    adaptador.py                traducción de familias y materiales a mediciones
    contraste.py                contraste completo de tablas CSV/Excel/JSON
    panel.py                    ModeloDesafio con el MISMO contrato del proyecto anterior

proyectos/infraestructura/
    publicaciones_desafio.py    decisiones, ensayos y fotografías publicadas
```

El dominio no abre archivos, no conoce Revit, HTTP ni el proveedor LLM. El caso de
uso recibe un cargador de proyecto; otros adaptadores pueden producir el mismo
contrato. No es un importador universal: un formato o criterio nuevo necesita
adaptación y pruebas. Proyectos con otras reglas necesitan estrategias explícitas.

No hay un frontend alternativo. Se conservan el mismo diseño, tema, navegación,
visor, gráficos y formularios del panel. Las extensiones presentan los datos
oficiales en las páginas existentes. Separar responsabilidades no implica
reemplazar la interfaz. No se añaden frameworks, bases de datos o microservicios.

El selector compartido permite ir y volver entre proyectos y entre V01/V02.
Los IDs originales se conservan; los enteros del visor son alias técnicos
estables y se identifican como tales, no como IDs de Revit. El registro manual
usa `/api/metrado` y el mismo caso de uso transaccional del proyecto anterior.

Cotizaciones y variaciones conserva su pantalla y casos de uso originales mediante
`CatalogoDesafio`. Los recursos se distinguen por APU para no fusionar especificaciones
o precios distintos. Se admiten propuestas documentadas sobre recursos independientes,
sin activar precios oficiales. No se cotiza cemento sin consumo desagregado ni mano
de obra sin implementar su dependencia con herramientas (%MO).

El visor existente dibuja 80 columnas, 116 vigas y cuatro losas reconstruidas
paramétricamente, con sus huecos. Sus volúmenes se contrastan contra los
metrados oficiales. ARQ/MEP sin coordenadas se muestran por partida y detalle,
no con ubicaciones ficticias. No es un IFC ni un levantamiento real.

### Contrato de proyecto

```text
id, nombre
economia: GG, utilidad, IGV
catalogo: código, descripción, unidad
versiones: versión → elementos
  elemento: id textual, atributos, relaciones, mediciones y fuente
  medición: concepto estable, regla, partida
precios: versión → código → PU
fuentes_precios: versión → código → archivo/hoja/celda
cuantias: parámetros de estimación
auditoria, apu, fuentes, limites, contraste
```

El concepto estable evita confundir:
- Las cinco mediciones del mismo muro (muro y cuatro acabados).
- La misma superficie de piso al cambiar cerámico por porcelanato.

## Pipeline y entradas/salidas

| Paso | Recibe | Devuelve |
|---|---|---|
| Adaptación | JSON oficial y tablas equivalentes | Proyecto normalizado con IDs y nulos originales |
| Contraste | CSV y cuatro Excel frente al JSON | Concordancia por fila/campo o error bloqueante |
| Validación | Elementos, relaciones, catálogo y reglas | Mediciones válidas o bloqueos visibles |
| Metrado | Variables y dependencias | Cantidad, unidad, fórmula, fuentes y relacionados |
| Presupuesto | Metrados y precios de la versión | Partidas y CD/GG/utilidad/IGV/total |
| Auditoría | Nueve filas declaradas + V01 | Hallazgos, referencias y candidatas |
| Comparación | Presupuestos V01 y V02 | Efectos y diferencia reconciliada |
| Revisión | Hallazgo y justificación | Decisión append-only, sin corregir el original |
| Publicación | Resultados completos y decisiones | Fotografía con hash, número, fecha y autor |
| Consulta cliente | Última publicación | Solo información publicada, nunca borrador |

## Fuentes oficiales

Los nueve archivos se conservan en `desafio_3/`, con SHA-256 calculado para el
informe. No se instala un extractor ni se genera `todo_el_contexto.txt`.

| Archivo | Uso |
|---|---|
| 01 PDF del desafío | Alcance, fórmulas, reglas económicas, cambios y entregables |
| 02 PDF arquitectura | Referencia geométrica académica |
| 03 PDF estructuras | Referencia de ejes, elementos y metrado |
| 04 CSV | Contraste de los 520 elementos V01 |
| 05 catálogo Excel | Contraste de 34 partidas, unidades y PU |
| 06 APU Excel | Contraste de todos los recursos de los tres APU |
| 07 auditoría Excel | Contraste de las nueve filas originales y catálogo |
| 08 modificaciones Excel | Contraste de ambas versiones, cambios y precios; origen del PU por celda |
| 09 JSON | Entrada estructurada de elementos, reglas, APU y registros |

Las fuentes equivalentes no se suman. Se comparan todas las filas de datos
solapados: elementos CSV y Excel, catálogo, recursos APU, auditoría, cambios y precios.
Las hojas informativas y los planos no se reinterpretan automáticamente como tablas.
Excel se lee con `data_only=True`; el sistema no afirma recalcular fórmulas Excel.
Los parciales presupuestales y APU se recalculan con las entradas de recursos.
Los PDF no constituyen un diseño verificado para ejecutar obra.

## Reglas implementadas

- Columnas: largo × ancho × altura libre.
- Vigas: luz libre suministrada × ancho × (peralte − espesor de losa).
  **No descontar columnas de nuevo.**
- Losas: área neta de huecos × espesor.
- Encofrado de columnas: perímetro × altura.
- Encofrado de vigas: luz libre × (ancho + dos caras bajo losa).
- Encofrado de losas: área neta menos proyecciones de columnas y vigas libres
  del nivel, según la convención académica.
- Acero: volumen de concreto × cuantía oficial por familia. **Estimación.**
- Muros: largo × altura menos vanos vinculados por `id_anfitrion`.
- Tarrajeo/pintura: una cara interior y una exterior, según el ejercicio.
- Pisos: superficie declarada; material determina partida.
- Ventanas: ancho × alto.
- Puertas, aparatos, electricidad: cantidades en unidades/puntos compatibles.
- Tuberías: longitudes suministradas.
- GG 10 % CD, utilidad 8 % CD, IGV 18 % subtotal; parámetros por proyecto.

Los nulos no se convierten a cero. Dimensiones requeridas ausentes, referencias
inválidas o unidades incompatibles generan bloqueos, no resultados fabricados.
No se publica un presupuesto con elementos bloqueados.

### Redondeo

Decimal desde la entrada; no redondear cantidades ni productos intermedios.
Agregar importes sin redondear y cerrar cada partida con HALF_UP a dos decimales.
GG, utilidad e IGV se cierran individualmente al céntimo.

El detalle individual muestra un importe orientativo redondeado; no se suma ese
importe para formar partidas. El reporte conserva también el importe sin redondear.

### Comparación

Identidad: elemento + concepto de medición, no solo código de partida.

```text
Efecto cantidad = (Q nueva − Q anterior) × PU anterior
Efecto precio = Q nueva × (PU nuevo − PU anterior)
```

Cuando la partida cambia, el segundo efecto se presenta como **reclasificación**.
Altas/bajas se separan; el residuo por cierre monetario aparece como redondeo.
La suma de componentes debe ser exactamente igual al cambio de CD.
Es una convención de atribución declarada, no una causalidad económica única.

## Resultados de referencia del caso

| Concreto | V01 m³ | V02 m³ |
|---|---:|---:|
| Columnas | 35.840 | 44.550 |
| Vigas | 69.552 | 60.249 |
| Losas | 274.240 | 342.800 |

M01: 9.31 m² en V01 y 8.41 m² en V02, por la ventana mayor.
APU: muro S/95, cerámico S/85, porcelanato S/125.
Estos valores están contrastados independientemente en pruebas.

El alcance generado —incluido encofrado y acero estimado— tiene:

| Resultado | V01 | V02 |
|---|---:|---:|
| CD | S/832,093.00 | S/954,969.80 |
| Total con indirectos e IGV | S/1,158,606.29 | S/1,329,699.94 |

No son un presupuesto completo ni una cotización comercial.
La utilidad presupuestal no equivale a rentabilidad neta inmobiliaria.

La auditoría conserva la primera copia de M01 como referencia y marca la segunda
como posible duplicado; propone revisar M02 sin partida, la unidad de columna,
el PU del piso y el parcial de puerta. Los tres controles quedan sin hallazgos.
Cinco filas se marcan porque un duplicado se identifica respecto de la primera:
no se interpreta que ambas filas sean necesariamente falsas.
No existe clave oficial de respuestas; las observaciones están razonadas.

## IA útil, opcional y acotada

El botón del elemento solicita una explicación apoyada en sus mediciones y
referencias entre versiones. Utiliza el cliente LLM existente (Ollama, OpenAI,
watsonx o Anthropic), configurado por variables de entorno.

- Sin proveedor: respuesta de reglas, identificada como tal.
- Con proveedor: salida estructurada y referencias restringidas.
- El texto no admite cifras nuevas; las cifras se muestran desde el cálculo.
- Si la respuesta no supera la validación, se abstiene.
- Las candidatas de partidas en la auditoría actual provienen de reglas, **no ML**.
- No se entrena otro modelo sobre copias de los mismos 16 departamentos.
- Ninguna explicación cambia cantidades, precios o decisiones.

La validación de estructura y citas no prueba la verdad semántica de un texto.
El ingeniero debe revisarlo. Una llamada externa envía evidencia del elemento al
proveedor configurado: revisar privacidad y condiciones antes de datos reales.
No se ha medido calidad de respuestas de un proveedor real en esta entrega.

## Cinco indicadores y protocolo

| Indicador | Evidencia | Estado/límite |
|---|---|---|
| Precisión | Pruebas con cantidades, APU e importes independientes | Casos académicos; no precisión de obra real |
| Productividad | Registro de tiempos manual/asistido y procedimiento | Pendiente de ensayo humano; no se inventa mejora |
| Trazabilidad | ID → regla → partida → PU → resultado → fuente | Disponible en inspector y JSON completo |
| Auditoría | Hallazgos esperados, controles y decisiones | Sin clave oficial, no ahorro acreditado |
| Actualización | Efectos por identidad y reconciliación | Convención explícita, incluye reclasificación |

Tolerancias: IDs, unidades, conteos y reconciliación exactos; cantidades de
referencia hasta 0.000001 en su unidad; moneda hasta S/0.01 bajo igual redondeo.
La tolerancia 1e-12 entre archivos solo absorbe representación numérica; no es una
tolerancia constructiva. No se usa un porcentaje genérico para esconder errores.

Productividad: misma tarea (auditar nueve registros V01 y justificar hallazgos),
mismos datos y exigencia de calidad. Registrar preparación, revisión humana,
errores, experiencia del operador y condiciones. La latencia de procesamiento
no es tiempo ahorrado. El formulario guarda datos declarados, no valida el ensayo.

## Uso y permisos

1. Ejecutar los comandos de la raíz descritos en README.
2. Abrir `/` y seleccionar Desafío 3 en el selector Modelo.
3. Si se configuraron claves, entrar por `/entrar?token=...` y volver al proyecto.
4. Usar Inicio → Visor → Partidas → Parte diario → Cronograma →
   Valorizaciones → Control → Configuración, sin cambiar de aplicación.
5. Revisar cantidades y registrar partes manuales con los formularios originales.
   Cronograma indica que no fue suministrado; no hereda el del edificio anterior.
6. Conservar decisiones en Control y pulsar Compartir cambios.
7. Abrir `/` en otra sesión sin clave y seleccionar el desafío para la vista cliente.

Sin claves, la aplicación conserva su modo local de ingeniero. Los lectores sin
publicación reciben un estado vacío. Las rutas POST rechazan lectores.
`/proyectos/desafio-3` solo redirige a la raíz y selecciona el proyecto.
Las publicaciones incluyen datos, geometría y registros manuales congelados.
Los nueve registros académicos nunca se convierten en ejecución real.

API:

```text
GET  /api/proyectos/desafio-3
POST /api/proyectos/desafio-3/decisiones   fila, decision, motivo
POST /api/proyectos/desafio-3/publicar    {}
POST /api/proyectos/desafio-3/asistente   elemento
POST /api/proyectos/desafio-3/ensayos     alcance, tiempos, procedimiento
```

Las publicaciones del desafío son distintas de las versiones de avance del
proyecto anterior. En esta entrega el cliente consulta la última publicación;
no hay selector de publicaciones históricas del desafío en esta entrega.

## Persistencia y confiabilidad

Estado en `.nexo-local/desafio-3/` o `NEXO_ESTADO_DESAFIO`.
Reemplazo atómico con flush/fsync y bloqueo por proceso. Reintentar la misma
publicación no crea otra; la última decisión idéntica también es idempotente.
Las decisiones no reescriben el original ni las publicaciones anteriores.
El hash encadenado detecta alteraciones accidentales, **no es firma digital ni
protege frente a quien pueda reescribir todo el archivo y recalcular hashes**.

Un solo proceso escritor; no hay bloqueo distribuido, base de datos o garantía
multiinstancia. Los esquemas y repositorios permiten evolucionar después sin
introducir infraestructura innecesaria ahora. Datos grandes requieren paginación
en servidor y almacenamiento diferente; la actual paginación visual no limita
el informe descargado.

## Sustento y papers

Las reglas del desafío son la autoridad para este ejercicio. Los papers
respaldan métodos concretos, no certifican nuestra aplicación:

- Breiman, L. (2001), *Random Forests*, Machine Learning 45, 5–32.
  https://doi.org/10.1023/A:1010933404324
  Sustento del clasificador heredado; no prueba generalización al nuevo proyecto.
- Besl, P. J. y McKay, N. D. (1992), *A Method for Registration of 3-D Shapes*.
  https://doi.org/10.1109/34.121791
  Referencia de registro ICP para el complemento nube–BIM conservado;
  no es requisito ni validación de captura real para el caso oficial.
- Fischler, M. A. y Bolles, R. C. (1981), *Random Sample Consensus*.
  https://doi.org/10.1145/358669.358692
  Referencia de estimación robusta cuando se utilice RANSAC;
  no se afirma que intervenga en el cálculo presupuestal nuevo.

El paquete no incluye IFC ni nube real. Se preservan los módulos previos, pero
el desafío no depende de vuelos, entrenamiento propio o evidencia inventada.

## Pendientes explícitos

- Medir productividad con personas y tareas equivalentes.
- Evaluar un proveedor LLM real, calidad y costo de respuestas.
- Incorporar un IFC o captura real si se aporta, sin confundirlos con la geometría
  paramétrica académica que ya se visualiza.
- Configurar cronograma, evidencia de dron e interpretación de partes específica
  antes de habilitarlos: no ejecutar simulaciones calibradas para el edificio anterior.
- Rentabilidad, demanda, ventas, costos reales y alternativas constructivas:
  requieren datos y evaluación adicional; no forman parte de esta implementación.

Pruebas: `python -m unittest discover -s tests -v`.
Recorrido Chromium: `python tests/navegador_desafio.py` (Playwright opcional).

Validación inicial: 39 pruebas de `tests/` aprobadas, 14 pruebas heredadas
de IA, seis de costos y tres de escaneo sintético. Prueba IFC real omitida
explícitamente por ausencia del archivo. Chromium verifica lector sin borrador,
inspector del elemento, asistente sin proveedor, decisión, publicación, lectura
del cliente. La corrección añade regresión de la misma interfaz/tema/navegación,
las nueve páginas (incluida Avance por dron), cambio de proyecto ida/vuelta, versiones, geometría con huecos,
registro nativo y publicación congelada. Esto no sustituye el ensayo de productividad
ni la evaluación de IA externa.

Tras la corrección: **44 pruebas de la suite principal aprobadas** y ambos
recorridos Chromium (proyecto anterior y desafío). Se comprobaron también el
formato nativo con capítulos oficiales y la cotización por el mismo formulario.
El Dockerfile copia el panel y las fuentes del build actual; la construcción
Docker no fue ejecutada en esta validación.
