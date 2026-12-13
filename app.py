from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import pandas as pd
import plotly.express as px
import requests
import streamlit as st
import sys
from fuentes import (
    DEPARTAMENTOS, INDECI, MEF, PUNTOS, SENAMHI,
    cargar_danos, cargar_mef, cargar_metas, pronostico, reportes_indeci, resumir,
)

st.set_page_config(page_title="Fenómeno del Niño | Perú", page_icon="🌦️", layout="wide")

BASE = Path(__file__).resolve().parent
DATOS = BASE / "datos"
ESCALA = {"Marco": "#8193ac", "Devengado": "#087c72"}


def csv_descarga(tabla):
    return tabla.to_csv(index=False).encode("utf-8-sig")


def soles(monto):
    return "S/ " + f"{monto / 1e6:,.2f}".replace(",", " ").replace(".", ",") + " M"


def porcentaje(valor):
    return "—" if pd.isna(valor) else f"{valor:.2f} %".replace(".", ",")


@st.cache_data
def presupuesto(ano):
    return cargar_mef(DATOS / f"{ano}-Gasto-Emergencias-FEN.csv")


lluvia_cache = st.cache_data(ttl=3600, show_spinner="Consultando Open-Meteo…")(pronostico)
reportes_cache = st.cache_data(ttl=3600, show_spinner="Consultando INDECI…")(reportes_indeci)

st.title("Fenómeno del Niño en el Perú")
st.write("Pronóstico de lluvia, reportes de emergencias y ejecución del gasto público.")
st.sidebar.header("Ámbito territorial")
region = st.sidebar.selectbox("Departamento", ["Todos", *sorted(DEPARTAMENTOS.values())])
st.sidebar.caption("El pronóstico solo cubre los puntos de consulta habilitados. Los reportes usan el departamento identificado en el enlace.")
proyecto = BASE / "dashboard-fen.zip"
if proyecto.exists():
    st.sidebar.download_button("Descargar proyecto para VS Code", proyecto.read_bytes(), proyecto.name, "application/zip")

seccion = st.radio(
    "Vista", ["Gestionar · Gasto", "Explorar · Datos MEF", "Anticipar · Lluvias", "Cuantificar · Daños", "Efectividad", "Metodología"],
    horizontal=True, label_visibility="collapsed",
)

if seccion == "Gestionar · Gasto":
    st.header("Ejecución presupuestaria")
    st.markdown(f"Fuente de referencia [MEF · Gasto Diario]({MEF}). Montos en soles.")
    
    if st.button("Actualizar datos del MEF"):
        with st.spinner("Consultando las fuentes del MEF..."):
            try:
                with TemporaryDirectory(dir=BASE) as temporal:
                    destino = Path(temporal)

                    resultado = subprocess.run(
                        [
                            sys.executable,
                            str(BASE / "scripts" / "extracción.py"),
                            "--output-dir", str(destino)
                        ],
                        cwd=BASE,
                        capture_output=True,
                        text=True,
                        timeout=300
                    )

                    if resultado.returncode != 0:
                        raise ValueError(resultado.stderr[-1500:])

                    archivos = [
                        "2015-Gasto-Fenomeno-Nino.csv",
                        "2016-Gasto-Fenomeno-Nino.csv",
                        "2017-Asignacion-FEN-MEF.csv",
                        "2025-Gasto-Emergencias-FEN.csv",
                        "2026-Gasto-Emergencias-FEN.csv",
                        "Asignacion-FEN-Comparativo-MEF.csv",
                        "Asignacion-FEN-MEF-metadata.json"
                    ]

                    for nombre in archivos:
                        if not (destino / nombre).is_file():
                            raise ValueError(f"Falta el archivo {nombre}")

                    if cargar_mef(destino / archivos[4]).empty:
                        raise ValueError("El MEF no devolvió datos de 2026.")

                    cargar_mef(destino / archivos[3])

                    for nombre in archivos:
                        (destino / nombre).replace(DATOS / nombre)

                presupuesto.clear()
                st.success("Datos del MEF actualizados correctamente.")

            except Exception as error:
                st.error(f"No se pudo actualizar: {error}")
    with st.expander("Comparativo presupuestario histórico"):
        historico = pd.read_csv(
            DATOS / "Asignacion-FEN-Comparativo-MEF.csv"
        )

        st.caption(
            "Información histórica del MEF. Los registros tienen "
            "distintos alcances presupuestarios y no deben sumarse."
        )

        columnas_montos = [
            "PIA_S/", "PIM_S/", "asignacion_reportada_S/",
            "marco_autorizado_S/", "monto_proyecto_S/",
            "devengado_S/"
        ]

        tabla = historico.copy()

        for columna in columnas_montos:
            tabla[columna] = tabla[columna].div(1_000_000).round(2)

        st.caption("Montos expresados en millones de soles.")

        
        anos = sorted(historico["anio"].unique())

        seleccion = st.multiselect(
            "Seleccionar años del comparativo",
            options=anos,
            default=anos
        )

        tabla_filtrada = tabla[
            tabla["anio"].isin(seleccion)
        ].sort_values("anio")

        nombres = {
            "anio": "Año",
            "medida": "Intervención presupuestaria",
            "PIA_S/": "PIA",
            "PIM_S/": "PIM",
            "asignacion_reportada_S/": "Asignación",
            "marco_autorizado_S/": "Marco autorizado",
            "monto_proyecto_S/": "Presupuesto proyectado",
            "devengado_S/": "Devengado",
            "alcance": "Alcance",
            "unidad": "Unidad original",
            "fuente": "Fuente"
        }

        st.dataframe(
            tabla_filtrada.rename(columns=nombres),
            hide_index=True,
            width="stretch"
        )

        st.caption(
            "Los valores vacíos representan información "
            "no disponible, no montos iguales a cero."
        )

        st.download_button(
            "Descargar comparativo histórico filtrado",
            csv_descarga(
                historico[historico["anio"].isin(seleccion)]
            ),
            "comparativo-historico-fen.csv",
            "text/csv"
        )

    filtro_ano, filtro_funcion, filtro_nivel = st.columns([1, 2, 2])
    ano = filtro_ano.selectbox("Año fiscal", [2026, 2025])
    datos = presupuesto(ano)
    if datos.empty:
        st.info(f"El archivo de {ano} contiene encabezados y ninguna fila. La ejecución de ese año queda sin dato.")
        st.stop()
    if region != "Todos":
        datos = datos.loc[datos["Departamento de la meta"].eq(region)]
    funciones = filtro_funcion.multiselect("Función presupuestaria", sorted(datos["FUNCION_NOMBRE"].dropna().unique()))
    niveles = filtro_nivel.multiselect("Nivel de gobierno", sorted(datos["NIVEL_GOBIERNO_NOMBRE"].dropna().unique()))
    if funciones:
        datos = datos.loc[datos["FUNCION_NOMBRE"].isin(funciones)]
    if niveles:
        datos = datos.loc[datos["NIVEL_GOBIERNO_NOMBRE"].isin(niveles)]
    if datos.empty:
        st.info("La selección no tiene registros.")
        st.stop()

    total = resumir(datos.assign(Selección="Total"), "Selección").iloc[0]
    fila1 = st.columns(3)
    fila2 = st.columns(2)

    for contenedor, etiqueta in zip(
        fila1, ["Marco", "Certificado", "Comprometido"]
    ):
        contenedor.metric(etiqueta, soles(total[etiqueta]))

    for contenedor, etiqueta in zip(
        fila2, ["Devengado", "Saldo"]
    ):
        contenedor.metric(etiqueta, soles(total[etiqueta]))

    avance, conversion = st.columns(2)
    avance.metric("Avance de ejecución", porcentaje(total["Avance (%)"]))
    conversion.metric(
        "Devengado sobre comprometido",
        porcentaje(total["Devengado sobre comprometido (%)"]),
        help="Devengado total ÷ compromiso anual total × 100. Mide el avance de los compromisos hacia el devengado. El cumplimiento de metas físicas se consulta en Efectividad.",
    )
    st.caption(f"{len(datos):,} registros del archivo fiscal {ano}. M = millones de soles.")

    dimensiones = {"Departamento de la meta": "Departamento de la meta", "Función presupuestaria": "FUNCION_NOMBRE",
                   "Nivel de gobierno": "NIVEL_GOBIERNO_NOMBRE", "Sector presupuestario": "SECTOR_NOMBRE"}
    dimension = st.selectbox("Agrupar gasto por", list(dimensiones),
                             index=0 if region == "Todos" else 1)
    resumen = resumir(datos, dimensiones[dimension]).rename(columns={dimensiones[dimension]: dimension})
    grafico = px.bar(resumen.head(15), y=dimension, x=["Marco", "Devengado"], barmode="group",
                     orientation="h", color_discrete_map=ESCALA,
                     labels={"value": "Soles", "variable": "Monto"})
    grafico.update_yaxes(autorange="reversed", title=None)
    grafico.update_layout(height=max(370, 33 * min(15, len(resumen))), legend_title=None)
    st.subheader("Marco y devengado")
    st.plotly_chart(grafico, width="stretch")
    if len(resumen) > 15:
        st.caption("El gráfico muestra los 15 grupos con mayor devengado. La tabla incluye todos los grupos.")
    formato = {col: st.column_config.NumberColumn(format="localized")
               for col in resumen.columns if col != dimension}
    st.dataframe(resumen, column_config=formato, hide_index=True, width="stretch")
    st.download_button("Descargar resumen", csv_descarga(resumen), f"resumen-mef-{ano}.csv", "text/csv")
    with st.expander("Ver registros y campos originales"):
        st.dataframe(datos, hide_index=True, width="stretch")
        st.download_button("Descargar registros filtrados", csv_descarga(datos), f"registros-mef-{ano}.csv", "text/csv")

elif seccion == "Explorar · Datos MEF":
    st.header("Exploración de conjuntos de datos del MEF")
    st.markdown(
        "Esta sección complementa el tablero temático FEN con el conjunto general "
        "de Gasto Devengado y con extractores/diccionarios específicos. Los archivos "
        "se guardan en `datos/` y pueden descargarse desde aquí."
    )
    gasto_dir = DATOS / "gasto_devengado"
    dic_dir = DATOS / "diccionarios"
    gasto_dir.mkdir(parents=True, exist_ok=True)
    dic_dir.mkdir(parents=True, exist_ok=True)

    pesta_gasto, pesta_fen, pesta_dic = st.tabs([
        "Gasto Devengado general", "Gasto de Emergencias FEN", "Diccionarios de variables"
    ])

    def ejecutar_script(nombre, argumentos, etiqueta):
        ruta_script = BASE / "scripts" / nombre
        comando = [sys.executable, str(ruta_script), *[str(x) for x in argumentos]]
        try:
            with st.spinner(etiqueta):
                resultado = subprocess.run(
                    comando, cwd=BASE, capture_output=True, text=True, timeout=900
                )
            if resultado.returncode != 0:
                detalle = (resultado.stderr or resultado.stdout or "Error sin detalle")[-2500:]
                st.error(detalle)
                return False
            if resultado.stdout.strip():
                st.code(resultado.stdout[-3500:])
            st.success("Extracción finalizada.")
            return True
        except subprocess.TimeoutExpired:
            st.error("La consulta superó el límite de 15 minutos. Puedes reducir la cantidad de registros e intentarlo otra vez.")
        except Exception as error:
            st.error(f"No se pudo ejecutar el extractor: {error}")
        return False

    def mostrar_csv(ruta, titulo):
        if ruta.is_file():
            try:
                tabla = pd.read_csv(ruta, encoding="utf-8-sig", low_memory=False)
                st.subheader(titulo)
                st.caption(f"{len(tabla):,} filas · {len(tabla.columns)} columnas · {ruta.name}")
                st.dataframe(tabla.head(500), hide_index=True, width="stretch")
                if len(tabla) > 500:
                    st.caption("Se muestran las primeras 500 filas para mantener ágil el tablero.")
                st.download_button(
                    f"Descargar {ruta.name}", ruta.read_bytes(), ruta.name, "text/csv",
                    key=f"descarga_{ruta.stem}"
                )
            except Exception as error:
                st.warning(f"El archivo existe, pero no se pudo previsualizar: {error}")

    with pesta_gasto:
        st.write("Consulta el conjunto general de Gasto Devengado del MEF. No está focalizado exclusivamente en el FEN.")
        c1, c2 = st.columns(2)
        anio_dev = c1.selectbox("Año del gasto devengado", list(range(2012, 2027)), index=14)
        limite_dev = c2.number_input("Máximo de registros (0 = todos)", min_value=0, value=5000, step=1000)
        busqueda_dev = st.text_input("Búsqueda opcional en los registros", placeholder="Ej. LIMA")
        archivo_dev = gasto_dir / f"Gasto_Devengado_{anio_dev}.csv"
        if st.button("Extraer Gasto Devengado", key="extraer_devengado"):
            args = ["--anio", anio_dev, "--max", int(limite_dev), "--salida", str(archivo_dev)]
            if busqueda_dev.strip():
                args += ["--q", busqueda_dev.strip()]
            ejecutar_script("gasto_devengado.py", args, "Consultando Gasto Devengado en el MEF...")
        mostrar_csv(archivo_dev, "Vista previa del Gasto Devengado")
        st.info("Este conjunto contiene gasto público general. Una coincidencia textual con ‘emergencia’ o ‘Niño’ no demuestra por sí sola que el gasto corresponda al FEN. No mezcles sus totales con los del conjunto temático.")

    with pesta_fen:
        st.write("Extractor alternativo del conjunto MEF ‘Gasto de Emergencias - FEN’. El tablero principal conserva su extractor temático original.")
        anio_fen = st.selectbox("Año del conjunto de Emergencias FEN", [2023, 2024, 2025, 2026], index=3)
        limite_fen = st.number_input("Máximo de registros FEN (0 = todos)", min_value=0, value=5000, step=1000, key="limite_fen")
        archivo_fen = gasto_dir / f"Gasto_Emergencias_FEN_{anio_fen}.csv"
        if st.button("Extraer Gasto de Emergencias FEN", key="extraer_fen_alt"):
            ejecutar_script("gasto_emergencias_fen.py", ["--anio", anio_fen, "--max", int(limite_fen), "--salida", str(archivo_fen)], "Consultando el conjunto FEN del MEF...")
        mostrar_csv(archivo_fen, "Vista previa del conjunto FEN")
        st.caption("Si la API no devuelve filas, el extractor intenta utilizar el CSV del portal MEF, según la disponibilidad del recurso.")

    with pesta_dic:
        st.write("Los diccionarios describen variables, tipos de dato y definiciones. Sirven para interpretar columnas; no identifican automáticamente todos los gastos atribuibles al FEN.")
        dic_dev = dic_dir / "Gasto_Devengado_Diccionario.csv"
        dic_fen = dic_dir / "Gasto_Emergencias_FEN_Diccionario.csv"
        d1, d2 = st.columns(2)
        with d1:
            if st.button("Actualizar diccionario de Gasto Devengado", key="dic_dev"):
                ejecutar_script("diccionario_devengado.py", ["--salida", str(dic_dev)], "Descargando el diccionario de Gasto Devengado...")
            mostrar_csv(dic_dev, "Diccionario de Gasto Devengado")
        with d2:
            if st.button("Actualizar diccionario de Emergencias FEN", key="dic_fen"):
                ejecutar_script("diccionario_fen.py", ["--salida", str(dic_fen)], "Descargando el diccionario de Emergencias FEN...")
            mostrar_csv(dic_fen, "Diccionario de Emergencias FEN")

elif seccion == "Anticipar · Lluvias":
    st.header("Precipitación prevista")
    st.markdown(f"Consulta complementaria de Open-Meteo por ciudad. Para avisos oficiales, consulta [SENAMHI]({SENAMHI}).")
    if region != "Todos" and region not in PUNTOS:
        st.info(f"El prototipo aún no tiene un punto de consulta configurado para {region}.")
        st.stop()
    ambito = st.selectbox("Departamento del punto", list(PUNTOS), index=1) if region == "Todos" else region
    ciudad, latitud, longitud = PUNTOS[ambito]
    st.caption(f"Punto de consulta en {ciudad} ({latitud:.2f}, {longitud:.2f}). Siete días, zona horaria de Lima.")
    if st.button("Consultar pronóstico"):
        try:
            tabla = lluvia_cache(latitud, longitud)
            figura = px.bar(tabla, x="Fecha", y="Lluvia prevista (mm)", color_discrete_sequence=["#187c94"])
            st.plotly_chart(figura, width="stretch")
            st.dataframe(tabla, hide_index=True, width="stretch")
        except (requests.RequestException, ValueError, KeyError):
            st.error("No se pudo consultar Open-Meteo. Vuelve a intentar en unos minutos.")
    st.caption("La lluvia prevista corresponde al punto elegido. La atribución al Fenómeno del Niño requiere análisis adicional.")

elif seccion == "Cuantificar · Daños":
    st.header("Emergencias e impactos reportados")
    reportes, danos = st.tabs(["Reportes públicos de INDECI", "Indicadores de daños"])
    with reportes:
        st.markdown(f"Lectura del [listado público de INDECI]({INDECI}). Se seleccionan enlaces sobre lluvias, inundaciones, huaicos y fenómenos afines.")
        st.caption("La consulta cubre la página visible. Puede incluir varias actualizaciones de una emergencia. El departamento se infiere del enlace.")
        if st.button("Consultar reportes"):
            try:
                tabla = reportes_cache()
                if region != "Todos":
                    tabla = tabla.loc[tabla["Departamento inferido"].eq(region)]
                if tabla.empty:
                    st.info("No se encontraron enlaces para esta selección en la página consultada.")
                else:
                    st.dataframe(tabla, column_config={"Fuente": st.column_config.LinkColumn()}, hide_index=True, width="stretch")
            except requests.RequestException:
                st.error("No se pudo consultar INDECI. Vuelve a intentar en unos minutos.")
    with danos:
        st.write("Carga cifras revisadas de reportes oficiales. Usa una fila por evento, departamento, indicador y unidad.")
        st.download_button("Descargar plantilla de daños", (DATOS / "plantilla_danos.csv").read_bytes(),
                           "plantilla_danos.csv", "text/csv")
        archivo = st.file_uploader("CSV de daños verificados", type=["csv"])
        if archivo is None:
            st.caption("Ejemplo inicial: evaluación preliminar del huaico de Manitea, Cusco. Cobertura de un solo evento.")
            archivo = DATOS / "danos_manitea.csv"
        if archivo is not None:
            try:
                datos = cargar_danos(archivo)
                if region != "Todos":
                    datos = datos.loc[datos["Departamento"].eq(region)]
                if datos.empty:
                    st.info("El archivo no contiene cifras para esta selección.")
                else:
                    datos["Año"] = datos["fecha"].dt.year
                    anos = sorted(datos["Año"].unique(), reverse=True)
                    ano_danos = st.selectbox("Año del registro de daños", anos)
                    datos = datos.loc[datos["Año"].eq(ano_danos)]
                    tabla = datos.groupby(["indicador", "unidad"], as_index=False)["valor"].sum()
                    st.caption("Suma de registros cargados por indicador y unidad. Una persona puede aparecer en más de un evento.")
                    st.dataframe(tabla, hide_index=True, width="stretch")
                    st.dataframe(datos, column_config={"fuente": st.column_config.LinkColumn()}, hide_index=True, width="stretch")
            except (ValueError, KeyError) as error:
                st.error(str(error))

elif seccion == "Efectividad":
    st.header("Cumplimiento de metas físicas")
    st.write("Compara el resultado verificado con la meta programada para el mismo indicador, departamento y periodo.")
    st.caption("Usa indicadores en los que un valor mayor representa mayor cumplimiento, como kilómetros rehabilitados, viviendas atendidas o hectáreas recuperadas.")
    st.download_button(
        "Descargar plantilla de metas físicas", (DATOS / "plantilla_metas.csv").read_bytes(),
        "plantilla_metas.csv", "text/csv",
    )
    archivo = st.file_uploader("CSV de metas y resultados verificados", type=["csv"])
    if archivo is None:
        st.info("Sin datos de efectividad física. Los CSV del MEF aportan montos y la muestra de INDECI aporta cifras de daños. Para calcular la métrica se requieren metas programadas y resultados verificados.")
        st.stop()
    try:
        metas = cargar_metas(archivo)
    except ValueError as error:
        st.error(str(error))
        st.stop()
    if region != "Todos":
        metas = metas.loc[metas["Departamento"].eq(region)]
    if metas.empty:
        st.info("El archivo no contiene metas físicas para esta selección.")
        st.stop()
    ano = st.selectbox("Año de evaluación", sorted(metas["ano"].unique(), reverse=True))
    metas = metas.loc[metas["ano"].eq(ano)]
    funcion = st.selectbox("Función de la intervención", ["Todas", *sorted(metas["funcion"].unique())])
    if funcion != "Todas":
        metas = metas.loc[metas["funcion"].eq(funcion)]
    opciones = list(metas.groupby(["indicador", "unidad"]).groups)
    indicador, unidad = st.selectbox("Indicador y unidad", opciones, format_func=lambda opcion: f"{opcion[0]} ({opcion[1]})")
    metas = metas.loc[metas["indicador"].eq(indicador) & metas["unidad"].eq(unidad)]
    programado = metas["meta_programada"].sum()
    logrado = metas["resultado_verificado"].sum()
    meta, resultado, cumplimiento = st.columns(3)
    meta.metric(f"Meta programada ({unidad})", f"{programado:g}")
    resultado.metric(f"Resultado verificado ({unidad})", f"{logrado:g}")
    cumplimiento.metric("Cumplimiento de metas", porcentaje(100 * logrado / programado))
    st.caption("El total divide la suma de resultados entre la suma de metas. El 100 % indica cumplimiento de la meta y los valores superiores indican que se superó.")
    st.dataframe(metas, column_config={"fuente": st.column_config.LinkColumn()}, hide_index=True, width="stretch")
    st.download_button("Descargar cumplimiento", csv_descarga(metas), "cumplimiento-metas.csv", "text/csv")

else:
    st.header("Cómo interpretar el tablero")
    st.markdown("""
**Anticipar.** Un pronóstico diario orienta el seguimiento de lluvias y se complementa con avisos oficiales.

**Cuantificar.** Los reportes documentan emergencias. Las cifras de daños se cargan con su unidad y enlace de origen para poder revisarlas.

**Gestionar.** El marco y el devengado permiten comparar la ejecución presupuestaria de las funciones y departamentos seleccionados.
El avance se calcula como devengado agregado dividido por marco agregado, cuando este es positivo. El saldo se calcula como marco menos devengado.
Los montos negativos del marco se conservan. El devengado sobre comprometido mide la proporción de obligaciones reconocidas respecto al compromiso anual agregado.

**Efectividad.** El cumplimiento físico se calcula con metas y resultados de la misma unidad y periodo. Como indicador de gestión, describe la entrega respecto de lo programado. Para evaluar una reducción de daños atribuible a una intervención se necesitan datos adicionales y un diseño de evaluación.

El gasto se agrupa por el código UBIGEO de la meta. El nombre original de la meta y el de la ejecutora siguen disponibles en el detalle.
La fecha de publicación registrada corresponde al dispositivo legal. El archivo de gasto carece de fecha de corte documentada.

Los paneles comparten el filtro territorial y mantienen sus propias fechas. Cruzarlos permite formular preguntas sobre prioridades y cobertura.
Vincular un gasto con una emergencia específica requiere un identificador común o evidencia documental.
""")
    st.download_button("Descargar diccionario reconstruido", (DATOS / "DICCIONARIO.md").read_bytes(),
                       "DICCIONARIO.md", "text/markdown")
