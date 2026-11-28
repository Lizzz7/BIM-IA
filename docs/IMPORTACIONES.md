# Importación multiproyecto sin base de datos

## Alcance

La interfaz común ahora es BIMbo: panorama y robot/chat conservan el contexto
de la obra seleccionada. El chat consulta presupuesto y costos en obras neutrales;
no registra automáticamente avances descritos en lenguaje libre. Las consultas
pueden usar el LLM configurado, con la verificación numérica existente, o el respaldo
determinista. Los lectores consultan exclusivamente lo publicado.

Una sola aplicación y el mismo selector/panel. Las fuentes se traducen al contrato
neutral `nexo-proyecto/1`. No se requieren nombres fijos, el proyecto anterior,
Revit abierto ni una instantánea HTML.

La implementación continúa sobre `features/desafio-3`, que ya incorpora `origin/dev`,
la integración DDD, los flujos de Soph, el dron y las adaptaciones seleccionadas de Liz.
No se fusiona el servidor SQLite independiente de Liz ni se sustituyen los flujos existentes.

| Entrada | Datos |
|---|---|
| CSV de presupuesto | Partidas, unidades, cantidades contractuales y PU. |
| CSV de elementos | Identidades externas y clasificación descriptiva; sin mallas inventadas. |
| CSV de vínculos | Relación explícita elemento–partida y cantidad asignada. |
| JSON neutral | Partidas, elementos, vínculos, geometría opcional, inicio e indirectos. |
| IFC | GUID, nombre, clase, nivel y mallas reales procesables en metros. |

IFC requiere `ifcopenshell`, incluido en `nexo-ia/requirements.txt`. No se utiliza
`Tag` como identidad interna ni se exige que el IFC provenga de Revit. No se extraen
automáticamente APU, cantidades contractuales, precios o correspondencias por nombre.
Las mallas pueden ser parciales: se informa cuántos elementos quedaron sin geometría.
La prueba automatizada genera y procesa un IFC4 real; no acredita todos los exportadores
ni todos los esquemas IFC.

## Uso

1. Arranca `python -m nexo.bootstrap` desde la raíz.
2. Abre `/` y pulsa **＋ Importar proyecto**.
3. Crea un proyecto (nombre libre) o selecciona uno importado.
4. Elige fecha de inicio y archivos.
5. Valida. En CSV puedes cambiar el tipo de tabla y asignar sus columnas.
6. Revisa los errores, advertencias, cinco filas de muestra y hashes de las fuentes.
7. Confirma. El panel abre la nueva obra con su versión.

Si JSON ya contiene `inicio`, puedes dejar el campo fecha vacío; si suministras
ambos, deben coincidir. No se inventa una fecha de inicio para CSV o IFC.
Si hay claves configuradas, entra como ingeniero mediante `/entrar?token=...`.
Esto también funciona cuando aún no hay proyectos publicados.

Para un IFC y un presupuesto CSV, puedes confirmar sin vínculos y registrar avances
globales por partida. Para seguimiento por elemento, incluye un CSV de vínculos
con `elemento_id` igual al GUID IFC, `item` igual al código presupuestal y `metrado`.
No mezcles un CSV de vínculos con uno de presupuesto: selecciona su tipo en el asistente.
Para actualizar una obra se carga el conjunto completo de fuentes, no un parche parcial.

## CSV

UTF-8 (con o sin BOM), delimitador coma, punto y coma o tabulador.
Cabeceras repetidas o ambiguas se rechazan o requieren mapeo explícito.

```csv
codigo,descripcion,unidad,cantidad,precio_unitario
01.01,Excavación,m3,100,25.50
```

Los nombres alternativos se asignan mediante el selector del asistente. Se mantienen
los ceros iniciales del código. Los códigos admiten letras y números, punto, guion,
guion bajo y barra. Deben ser únicos: no se consolidan duplicados silenciosamente.

Acepta coma decimal si el delimitador es punto y coma, o el valor está correctamente
entrecomillado. No admite separadores de miles. No acepta cantidades/precios negativos,
NaN, infinitos ni booleanos. Una celda vacía no se convierte en cero.
Se limita cada valor a 10¹⁵ y a doce posiciones decimales.
Las unidades son explícitas; los vínculos que suministran unidad deben coincidir
con la del presupuesto. No se convierten automáticamente kg/t o m²/m³.

## JSON neutral

```json
{
  "esquema": "nexo-proyecto/1",
  "inicio": "2026-11-01",
  "pie": {"gg": 0.10, "ut": 0.05, "igv": 0.18},
  "partidas": [
    {"item": "01.01", "desc": "Excavación", "und": "m3", "metrado": 100, "pu": 25.5}
  ],
  "elementos": [
    {"id": "elemento-externo-1", "tipo": "Excavación sector A", "nivel": "Terreno"}
  ],
  "vinculos": [
    {"elemento_id": "elemento-externo-1", "item": "01.01", "metrado": 100}
  ],
  "geometria": []
}
```

- También acepta una lista JSON de partidas, usando la fecha del formulario.
- `pie` usa fracciones entre 0 y 1. Si falta, no se añaden GG, utilidad o IGV y se advierte.
- Importes en PEN; este contrato no ofrece conversión de monedas.
- `id` es la identidad externa. El panel utiliza un alias numérico estable y
  seguro para JavaScript; nunca se exige un `ElementId` de Revit.
- `geometria` opcional: objetos `{"id":"identidad externa","v":[...]}`.
  Cada nueve coordenadas numéricas finitas representa un triángulo en metros.
- Los campos desconocidos y las versiones de esquema incompatibles se rechazan.
  No hay lector universal para cualquier JSON ni mapeador de estructuras JSON anidadas.
- Las referencias elemento–partida desconocidas o duplicadas bloquean la confirmación.
- El total vinculado distinto al contractual se advierte, no se corrige automáticamente.
- El contrato inicial no importa avances históricos ni documentos de valorización.
  Los avances nuevos se registran con el flujo existente del panel.

## Organización y dependencias

```text
web/importaciones.js → api/importaciones.py → bootstrap.importaciones()
                                                ↓
                  modulos/importaciones/aplicacion/servicio.py
                         ↓                      ↓
                dominio/formato.py       puertos de persistencia
                                                ↑
                           infraestructura/archivos.py

Lectores inyectados: integraciones/csv, integraciones/json, integraciones/ifc
Panel compatible: modulos/proyectos/infraestructura/modelo_importado.py
```

El dominio valida datos sin acceder a HTTP, carpetas ni proveedores.
El caso de uso combina fuentes, normaliza y prepara la vista previa.
Los adaptadores técnicos permanecen fuera del dominio.

## Persistencia, compatibilidad y recuperación

```text
NEXO_MODELOS/
└── p-<uuid>/
    ├── proyecto.json
    ├── .importaciones/<token>/    Vista previa aún no confirmada
    ├── V0001/
    │   ├── modelo.json
    │   ├── preparacion.json
    │   ├── normalizado.json
    │   └── originales/
    └── V0002/                    Otra importación completa
```

- Por defecto: `nexo-ia/modelos/`, excluido de Git. Estado mutable:
  `nexo-ia/estado/<proyecto_id>/`, también excluido.
- Una vista previa no aparece en el catálogo hasta confirmar.
- La publicación de cada versión usa renombrado en el mismo filesystem:
  aparece completa o no aparece. Los JSON técnicos usan reemplazo atómico.
- Confirmar varias veces el mismo token o contenido normalizado no duplica versiones.
- Solo la última versión importada acepta nuevos registros; una pestaña obsoleta
  recibe un aviso para recargar.
- No se permite retirar partidas/vínculos con registros ni cambiar sus unidades.
  Tampoco vincular una partida que ya tenga registros globales sin migrarlos primero.
- La confirmación y el registro de avances comparten bloqueo dentro del proceso.
- Cada pestaña fija modelo y versión en sus peticiones API para evitar que cambiar
  la cookie en otra pestaña desvíe registros a otra obra.
- Los lectores sin publicación no reciben el borrador. Las publicaciones de avance
  mantienen la referencia a la versión inmutable de datos que se compartió.
- Las obras originales no se sobrescriben ni se migran automáticamente.
  Las valorizaciones siguen en el navegador, separadas por identidad del proyecto.
- Respalda **ambas** carpetas de modelos/estado y exporta tus documentos del navegador.
  No edites los JSON de una versión confirmada: importa una nueva.
- Las vistas previas abandonadas se conservan; aún no hay política automática de
  caducidad o limpieza. No borres una versión confirmada para liberar espacio.

## Capacidades y límites

- Presupuesto y avances manuales disponibles si se suministran partidas válidas.
- Visor disponible si se suministra geometría. Sin mallas se mantiene el resto del panel.
  El estado de un elemento neutral se completa cuando todas sus cantidades vinculadas
  positivas están cubiertas; no se presupone una partida principal de concreto.
- No se fabrica cronograma; SPI y plazo no se presentan como resultados calculados.
- Auditoría neutral inicial: mayor metrado por elemento o partida global, con evidencia.
  No ejecuta reglas de solapes/materiales de Revit ni entrenamientos ML sobre datos incompletos.
- El flujo heredado de dron y simulaciones se conserva en sus obras compatibles.
  En una obra neutral todavía no se activa: faltan reglas de ejecución/clasificación
  y georreferencia validadas. No confundir importar geometría con habilitar todo Scan-vs-BIM.
- No se importan APU mediante este contrato inicial; no se inventan recursos para cotizar.
- Hasta 10 archivos y 100 000 filas/elementos por colección. El asistente limita la
  selección a 22 MB; HTTP admite 32 MB incluyendo base64/JSON
  (`NEXO_MAX_IMPORTACION_MB` configura el límite HTTP).
- Geometría IFC limitada a 1 millón de caras. Procesamiento síncrono y escritura
  de un único proceso. Sin base de datos, colas distribuidas ni garantía multiinstancia.
- Para uso local experimental; no es autenticación/aislamiento por organización ni
  un servicio endurecido para Internet. El importador no envía archivos a proveedores IA.

## Pruebas

```text
python -m unittest discover -s tests -p "test_importaciones*.py" -v
python -m unittest discover -s tests -v
python tests/navegador_importaciones.py
python tests/navegador_desafio.py
```

Pruebas con estado temporal: CSV con mapeo/decimales, JSON, IFC4 generado,
versiones, idempotencia concurrente, aislamiento de obras, reinicio del catálogo,
protección del historial, permisos, publicación y navegación en Chromium.
Para navegador: instala `playwright` y ejecuta `python -m playwright install chromium`.
