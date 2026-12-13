# Trabajo-Final-LP-II-Grupo-4-Econ-mico-Legal
Sección económica lega realizada por el grupo 4

# Dashboard presupuestal del Fenómeno El Niño

El extractor trabaja con conjuntos del MEF que ya están focalizados en El Niño
y emergencias FEN. No descarga el presupuesto público completo.

## Estructura

```text
datos/                 # CSV focalizados y resúmenes generados
scripts/extracción.py  # Consulta del catálogo y extracción
requirements.txt
```

## Instalar y ejecutar en PowerShell

Desde la carpeta raíz del proyecto:

```powershell
# Crear y activar el entorno virtual (si aún no existe)
python -m venv venv
.\venv\Scripts\Activate.ps1

# Instalar las dependencias
python -m pip install -r requirements.txt

# Consultar recursos y descargar solo archivos FEN disponibles
python .\scripts\extracción.py
```

La descarga inicial incluye los recursos focalizados de 2015, 2016, 2025 y
2026, además de los resúmenes oficiales de 2017 y 2027. Para escoger años:

```powershell
python .\scripts\extracción.py --years 2017 2026 2027
```

Para listar los recursos FEN publicados en el catálogo sin descargar datos:

```powershell
python .\scripts\extracción.py --list-resources
```

## Archivos generados

- `2015-Gasto-Fenomeno-Nino.csv` y `2016-Gasto-Fenomeno-Nino.csv`: conjunto MEF de intervenciones de lluvias y FEN 2015–2016. Si el datastore de filas no está indexado, se usa el CSV focalizado que enlaza el catálogo.
- `2025-Gasto-Emergencias-FEN.csv` y `2026-Gasto-Emergencias-FEN.csv`: conjunto MEF “Ejecución del Gasto de Emergencias - FEN”, consultado primero con `datastore_search`.
- `2017-Asignacion-FEN-MEF.csv`: PIA/PIM/devengado reportados por el MEF para la actividad 5005978 y una fila de referencia del PP 0068 completo.
- `Asignacion-FEN-Comparativo-MEF.csv`: tabla compacta con cifras comparables y alcance explícito.
- `Asignacion-FEN-MEF-metadata.json`: recursos, método de descarga y notas de cobertura.

El recurso temático 2025 consultado por el extractor no devolvió filas. Esto
significa “sin registros publicados en ese recurso al ejecutar la consulta”,
no una asignación presupuestal de S/ 0.

El reporte de 2017 describe la actividad 5005978 “Atención frente a lluvias y
peligros asociados”: PIA S/ 0, PIM S/ 1 470 millones y devengado S/ 1 246
millones. También reporta el PP 0068 completo con PIA S/ 748,2 millones y PIM
S/ 4 360,5 millones; este programa comprende otras emergencias, gestión de
riesgos y reconstrucción, por lo que no debe presentarse como gasto exclusivo
del FEN.

Para 2026, el comparativo suma el campo `MARCO_PRESUPUESTAL` del conjunto
temático FEN y, por separado, la actividad cuyo nombre menciona
“Intervenciones extraordinarias del Fenómeno El Niño”. Ese marco es presupuesto
vigente/modificado de las intervenciones incluidas; no es PIA. Para 2027, el
MEF publica S/ 2 488 millones para intervenciones FEN en la guía del Proyecto
de Presupuesto 2027. Se guarda en `monto_proyecto_S/`, no como PIA ni como gasto
ejecutado; el recurso temático de ejecución 2027 aún no existe.

El comparativo separa `PIA_S/`, `PIM_S/`, `asignacion_reportada_S/`,
`marco_autorizado_S/` y `monto_proyecto_S/` porque proceden de fuentes y
conceptos distintos. En los recursos 2015–2016, `asignacion_reportada_S/` suma
`ASIGNACION_PRESUPUESTARIA` del conjunto mensual; no se etiqueta como PIA ni
PIM. El diccionario del dataset no está publicado en su enlace de recurso, por
lo que el dashboard debe conservar el nombre de campo y la fuente junto al
monto. La suma de asignación en estos archivos no se repite entre meses al
agrupar por las demás dimensiones presupuestales.

## Fuentes oficiales

- [Catálogo de intervenciones de lluvias 2015–2016 y FEN](https://datosabiertos.mef.gob.pe/dataset/intervenciones-periodo-de-lluvias-2015-2016-y-fenomeno-el-nino)
- [Ejecución del Gasto de Emergencias - FEN](https://datosabiertos.mef.gob.pe/dataset/ejecucion-del-gasto-de-emergencias-fen)
- [Informe MEF del PP 0068, cifras 2017](https://cdn.www.gob.pe/uploads/document/file/7378537/6293220-informe-de-desempeno-del-programa-presupuestal-0068_26-09-18.pdf)
- [Guía MEF del Proyecto de Presupuesto 2027](https://www.mef.gob.pe/pl-guia-presupuesto-publico-2027/index.html)
- API de catálogo: `https://datosabiertos.mef.gob.pe/Rest/PortalWebDatasetDetalle/v1.0/getDatasetDetalle`
- API de filas: `https://api.datosabiertos.mef.gob.pe/DatosAbiertos/v1/datastore_search`

## Dashboard interactivo del Fenómeno del Niño

El proyecto incorpora un dashboard desarrollado con Streamlit,
Pandas y Plotly para visualizar información presupuestaria,
meteorológica y reportes de daños relacionados con el
Fenómeno del Niño en el Perú.

### Funcionalidades

- Visualización de indicadores de ejecución presupuestaria.
- Comparativo histórico de asignaciones presupuestarias.
- Filtros por año, departamento y nivel de gobierno.
- Descarga de información en formato CSV.
- Consulta de pronósticos de lluvia mediante Open-Meteo.
- Consulta de reportes de emergencias de INDECI.
- Análisis de daños y efectividad de las intervenciones.
- Actualización bajo demanda mediante el extractor del MEF.

### Ejecución del dashboard

Instalar las dependencias del proyecto:

```bash
python -m pip install -r requirements.txt
```

Ejecutar la aplicación:

```bash
python -m streamlit run app.py
```

Acceder desde el navegador a:

http://localhost:8501

### Componentes del dashboard

- `app.py`: interfaz, indicadores, filtros y visualizaciones.
- `fuentes.py`: consulta y procesamiento de información.
- `datos/`: almacenamiento de los conjuntos de datos.
- `scripts/`: scripts de extracción de información del MEF.
- `.streamlit/`: configuración visual de la aplicación.

### Limitaciones

La disponibilidad y actualización de los datos dependen
de las fuentes oficiales consultadas. Los registros
presupuestarios históricos poseen distintos alcances
y no deben sumarse indiscriminadamente.

Los pronósticos meteorológicos no representan por sí solos
una predicción de daños atribuibles al Fenómeno del Niño.

La actualización de los datos del MEF se realiza bajo demanda
y no constituye una actualización diaria programada.

## Exploración complementaria de datos MEF

La vista **Explorar · Datos MEF** incorpora cuatro herramientas adicionales:

- `scripts/gasto_devengado.py`: descarga gasto devengado general por año (2012–2026), con límite opcional de filas y búsqueda textual. No es un conjunto exclusivo del FEN.
- `scripts/gasto_emergencias_fen.py`: extractor alternativo del conjunto de Emergencias FEN (2023–2026), con respaldo CSV del portal cuando corresponde.
- `scripts/diccionario_devengado.py`: descarga el diccionario de variables del Gasto Devengado y marca términos relacionados con FEN en sus descripciones.
- `scripts/diccionario_fen.py`: descarga el diccionario del conjunto de Emergencias FEN.

Los resultados se guardan en `datos/gasto_devengado/` y `datos/diccionarios/`. Los archivos generales no se cargan con `cargar_mef()`, porque tienen una estructura distinta a los CSV temáticos que alimentan los indicadores principales. No se deben sumar los registros del conjunto general y los del FEN sin una regla de identificación que evite duplicidades.

Desde la vista nueva puedes ejecutar cada extracción y descargar el CSV. La consulta depende de la disponibilidad de la API o del portal del MEF y requiere conexión a Internet.