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
from mapa import (
    ALERTA, ARCILLA, AVANCE, LLUVIA, MONTO, PETROLEO, PIZARRA, TINTA, centros_provinciales, columna_provincia, mapa_provincias,
    normalizar, panel_mapa,
)

st.set_page_config(page_title="Fenómeno del Niño | Perú", page_icon="🌦️", layout="wide")

BASE = Path(__file__).resolve().parent
DATOS = BASE / "datos"
ESCALA = {"Marco": PIZARRA, "Devengado": PETROLEO}

# Ajustes que el archivo .streamlit/config.toml no cubre.
st.markdown("""<style>
.block-container {max-width: 1200px; padding-top: 3rem;}
h1, h2, h3 {letter-spacing: -0.015em;}
.block-container h2 {border-bottom: 1px solid #DDE3E8; padding-bottom: .6rem; margin-bottom: .8rem;}
[data-testid="stMetric"] {background: #F5F7F8; border-radius: 6px; padding: .9rem 1.1rem;
                          border-left: 3px solid #0F6B6B;}
[data-testid="stMetricValue"] {font-size: 1.7rem; font-variant-numeric: tabular-nums;}
</style>""", unsafe_allow_html=True)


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
region = st.sidebar.selectbox("Departamento", ["Todos", *sorted(DEPARTAMENTOS.values())], key="region")
st.sidebar.caption("Elige aquí o haz clic en el mapa. El departamento se mantiene al cambiar de vista.")
proyecto = BASE / "dashboard-fen.zip"
if proyecto.exists():
    st.sidebar.download_button("Descargar proyecto para VS Code", proyecto.read_bytes(), proyecto.name, "application/zip")

VISTAS = ["Gestionar · Gasto", "Explorar · Datos MEF", "Anticipar · Lluvias",
          "Cuantificar · Daños", "Efectividad", "Metodología"]
st.session_state.setdefault("seccion", VISTAS[0])


def mantener_vista():
    """Evita que la barra quede sin selección al pulsar la vista ya activa."""
    if st.session_state["seccion"] is None:
        st.session_state["seccion"] = st.session_state["ultima_vista"]


seccion = st.segmented_control(
    "Vista", VISTAS, key="seccion", on_change=mantener_vista, label_visibility="collapsed",
)
st.session_state["ultima_vista"] = seccion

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
    funciones = filtro_funcion.multiselect("Función presupuestaria", sorted(datos["FUNCION_NOMBRE"].dropna().unique()))
    niveles = filtro_nivel.multiselect("Nivel de gobierno", sorted(datos["NIVEL_GOBIERNO_NOMBRE"].dropna().unique()))
    if funciones:
        datos = datos.loc[datos["FUNCION_NOMBRE"].isin(funciones)]
    if niveles:
        datos = datos.loc[datos["NIVEL_GOBIERNO_NOMBRE"].isin(niveles)]

    indicadores = {"Avance de ejecución": "Avance (%)", "Presupuesto (Marco)": "Marco",
                   "Devengado": "Devengado", "Saldo": "Saldo"}
    etiqueta_mapa = st.radio("Colorear el mapa por", list(indicadores), horizontal=True)
    indicador = indicadores[etiqueta_mapa]
    es_monto = indicador != "Avance (%)"
    por_dep = resumir(datos, "Departamento de la meta").set_index("Departamento de la meta")
    detalle = panel_mapa(DATOS, por_dep[indicador], etiqueta_mapa, soles if es_monto else porcentaje,
                         "gasto", colores=MONTO if es_monto else AVANCE,
                         log=es_monto)

    if region != "Todos":
        datos = datos.loc[datos["Departamento de la meta"].eq(region)]
    with detalle:
        if datos.empty:
            st.info("La selección no tiene registros.")
        elif region == "Todos":
            ranking = por_dep[indicador].dropna().nlargest(10).rename_axis("Departamento").reset_index(name=etiqueta_mapa)
            st.markdown(f"**Diez primeros en {etiqueta_mapa.lower()}**")
            figura = px.bar(ranking, x=etiqueta_mapa, y="Departamento", orientation="h",
                            color_discrete_sequence=[PETROLEO])
            figura.update_yaxes(autorange="reversed", title=None)
            figura.update_layout(height=500, margin=dict(l=0, r=0, t=0, b=0))
            st.plotly_chart(figura, width="stretch")
        elif columna_provincia(datos) is None:
            st.markdown(f"**Marco y devengado por función en {region}**")
            por_funcion = resumir(datos, "FUNCION_NOMBRE").nlargest(8, "Marco")
            figura = px.bar(por_funcion, y="FUNCION_NOMBRE", x=["Marco", "Devengado"], barmode="group",
                            orientation="h", color_discrete_map=ESCALA, labels={"value": "Soles"})
            figura.update_yaxes(autorange="reversed", title=None)
            figura.update_layout(height=450, margin=dict(l=0, r=0, t=0, b=0),
                                 legend=dict(orientation="h", title=None))
            st.plotly_chart(figura, width="stretch")
            st.caption("El conjunto temático FEN no registra provincia, por eso el gasto llega hasta departamento.")
        else:
            columna = columna_provincia(datos)
            claves = datos[columna].fillna("").map(normalizar)
            por_prov = resumir(datos.assign(_prov=claves), "_prov").set_index("_prov")
            provincia = mapa_provincias(DATOS, region, por_prov[indicador], etiqueta_mapa,
                                        soles if es_monto else porcentaje, "gasto",
                                        colores=MONTO, log=es_monto)
            st.caption(f"Provincia según la columna {columna}.")
            if provincia:
                datos = datos.loc[claves.eq(provincia)]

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

    conjunto = st.radio(
        "Conjunto", ["Gasto Devengado general", "Gasto de Emergencias FEN", "Diccionarios de variables"],
        horizontal=True, key="conjunto_mef",
    )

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

    def explorar_csv(ruta, titulo, clave):
        """Vista previa filtrada por el departamento y la provincia del mapa."""
        if not ruta.is_file():
            panel_mapa(DATOS, pd.Series(dtype=float), "Montos", soles, clave)
            return
        try:
            tabla = pd.read_csv(ruta, encoding="utf-8-sig", dtype=str)
        except Exception as error:
            st.warning(f"El archivo existe, pero no se pudo leer: {error}")
            return
        montos = [c for c in tabla.columns if c.startswith(("MONTO", "MARCO", "SALDO"))]
        for columna in montos:
            tabla[columna] = pd.to_numeric(tabla[columna], errors="coerce")
        if "DEPARTAMENTO_META" in tabla:
            departamento = tabla["DEPARTAMENTO_META"].fillna("").str.strip().str.zfill(2).map(DEPARTAMENTOS)
        elif "DEPARTAMENTO_EJECUTORA_NOMBRE" in tabla:
            nombres = {normalizar(n): n for n in DEPARTAMENTOS.values()}
            departamento = tabla["DEPARTAMENTO_EJECUTORA_NOMBRE"].fillna("").map(normalizar).map(nombres)
        else:
            departamento = pd.Series(index=tabla.index, dtype=object)

        st.subheader(titulo)
        if montos:
            monto = st.selectbox("Monto que colorea el mapa", montos,
                                 index=montos.index("MONTO_DEVENGADO") if "MONTO_DEVENGADO" in montos else 0,
                                 key=f"monto_{clave}")
            valores = tabla.groupby(departamento)[monto].sum()
        else:
            monto, valores = "Registros", tabla.groupby(departamento).size()
        formato = soles if montos else "{:,.0f}".format
        detalle = panel_mapa(DATOS, valores, monto, formato, clave, colores=MONTO, log=True)

        filtrada = tabla if region == "Todos" else tabla.loc[departamento.eq(region)]
        columna = columna_provincia(filtrada)
        with detalle:
            if region == "Todos":
                st.info("Elige un departamento en el mapa para ver sus registros y provincias.")
            elif columna is None:
                st.info("Este archivo no tiene una columna de provincia.")
            else:
                claves = filtrada[columna].fillna("").map(normalizar)
                # La provincia de la ejecutora solo vale si ella está en el mismo departamento.
                if "EJECUTORA" in columna and "DEPARTAMENTO_EJECUTORA_NOMBRE" in filtrada:
                    mismo = filtrada["DEPARTAMENTO_EJECUTORA_NOMBRE"].fillna("").map(normalizar).eq(normalizar(region))
                    claves = claves.where(mismo, "")
                por_prov = (filtrada.groupby(claves)[monto].sum() if montos
                            else filtrada.groupby(claves).size())
                provincia = mapa_provincias(DATOS, region, por_prov, monto, formato, clave,
                                            colores=MONTO, log=True)
                if "EJECUTORA" in columna:
                    st.caption("La provincia es la de la unidad ejecutora, no necesariamente la de la obra.")
                if provincia:
                    filtrada = filtrada.loc[claves.eq(provincia)]

        st.warning("El mapa suma solo las filas extraídas en este archivo. Si limitaste la cantidad "
                   "o usaste una búsqueda, no representa el total del departamento.")
        st.caption(f"{len(filtrada):,} de {len(tabla):,} filas · {ruta.name}")
        st.dataframe(filtrada.head(500), hide_index=True, width="stretch")
        if len(filtrada) > 500:
            st.caption("Se muestran las primeras 500 filas. La descarga incluye toda la selección.")
        st.download_button("Descargar la selección", csv_descarga(filtrada),
                           f"seleccion_{ruta.name}", "text/csv", key=f"descarga_{clave}")

    if conjunto == "Gasto Devengado general":
        st.write("Consulta el conjunto general de Gasto Devengado del MEF. No está focalizado exclusivamente en el FEN.")
        c1, c2 = st.columns(2)
        anio_dev = c1.selectbox("Año del gasto devengado", list(range(2012, 2027)), index=14)
        limite_dev = c2.number_input("Máximo de registros (0 = todos)", min_value=0, value=5000, step=1000)
        busqueda_dev = st.text_input("Búsqueda opcional en los registros", placeholder="Ej. LIMA")
        if region != "Todos" and st.checkbox(f"Extraer solo filas que mencionen {region}"):
            busqueda_dev = region.upper()
        archivo_dev = gasto_dir / f"Gasto_Devengado_{anio_dev}.csv"
        if st.button("Extraer Gasto Devengado", key="extraer_devengado"):
            args = ["--anio", anio_dev, "--max", int(limite_dev), "--salida", str(archivo_dev)]
            if busqueda_dev.strip():
                args += ["--q", busqueda_dev.strip()]
            ejecutar_script("gasto_devengado.py", args, "Consultando Gasto Devengado en el MEF...")
        explorar_csv(archivo_dev, "Gasto Devengado extraído", "devengado")
        st.info("Este conjunto contiene gasto público general. Una coincidencia textual con ‘emergencia’ o ‘Niño’ no demuestra por sí sola que el gasto corresponda al FEN. No mezcles sus totales con los del conjunto temático.")

    elif conjunto == "Gasto de Emergencias FEN":
        st.write("Extractor alternativo del conjunto MEF ‘Gasto de Emergencias - FEN’. El tablero principal conserva su extractor temático original.")
        anio_fen = st.selectbox("Año del conjunto de Emergencias FEN", [2023, 2024, 2025, 2026], index=3)
        limite_fen = st.number_input("Máximo de registros FEN (0 = todos)", min_value=0, value=5000, step=1000, key="limite_fen")
        archivo_fen = gasto_dir / f"Gasto_Emergencias_FEN_{anio_fen}.csv"
        if st.button("Extraer Gasto de Emergencias FEN", key="extraer_fen_alt"):
            ejecutar_script("gasto_emergencias_fen.py", ["--anio", anio_fen, "--max", int(limite_fen), "--salida", str(archivo_fen)], "Consultando el conjunto FEN del MEF...")
        explorar_csv(archivo_fen, "Conjunto FEN extraído", "fen_alt")
        st.caption("Si la API no devuelve filas, el extractor intenta utilizar el CSV del portal MEF, según la disponibilidad del recurso.")

    else:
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
    st.markdown(f"Consulta complementaria de Open-Meteo. Para avisos oficiales, consulta [SENAMHI]({SENAMHI}).")
    if st.button("Consultar pronóstico"):
        st.session_state["ver_lluvia"] = True
    activo = st.session_state.get("ver_lluvia", False)
    mm = lambda valor: f"{valor:.1f} mm".replace(".", ",")

    def consultar(puntos):
        """Pronóstico de varios puntos; los que fallan quedan sin dato."""
        tablas = {}
        with st.spinner("Consultando Open-Meteo…"):
            for nombre, (latitud, longitud) in puntos.items():
                try:
                    tablas[nombre] = lluvia_cache(latitud, longitud)
                except (requests.RequestException, ValueError, KeyError):
                    pass
        if len(tablas) < len(puntos):
            st.warning(f"No se obtuvo el pronóstico de {len(puntos) - len(tablas)} punto(s).")
        return tablas

    def acumulado(tablas):
        return pd.Series({n: t["Lluvia prevista (mm)"].sum() for n, t in tablas.items()}, dtype=float)

    capitales = consultar({n: (lat, lon) for n, (_, lat, lon) in PUNTOS.items()}) if activo else {}
    detalle = panel_mapa(DATOS, acumulado(capitales), "Lluvia de 7 días en la capital", mm,
                         "lluvia", colores=LLUVIA)
    with detalle:
        if region == "Todos":
            st.info("Elige un departamento para ver la lluvia prevista en sus provincias.")
        else:
            centros = centros_provinciales(DATOS, region)
            provincias = consultar(centros) if activo else {}
            provincia = mapa_provincias(DATOS, region, acumulado(provincias), "Lluvia de 7 días", mm,
                                        "lluvia", colores=LLUVIA)

    if not activo:
        st.info("Pulsa «Consultar pronóstico» para colorear los mapas.")
    elif region != "Todos":
        if provincia:
            tabla = provincias.get(provincia)
            lugar = f"centro de la provincia de {provincia.title()}"
        else:
            tabla = capitales.get(region)
            lugar = PUNTOS[region][0]
        if tabla is not None:
            st.subheader(f"Siete días en {lugar}")
            figura = px.bar(tabla, x="Fecha", y="Lluvia prevista (mm)", color_discrete_sequence=[PETROLEO])
            st.plotly_chart(figura, width="stretch")
            st.dataframe(tabla, hide_index=True, width="stretch")
    st.caption("Cada valor corresponde a un punto (la capital o el centro de la provincia), no al promedio "
               "de su territorio. La atribución al Fenómeno del Niño requiere análisis adicional.")

elif seccion == "Cuantificar · Daños":
    st.header("Emergencias e impactos reportados")
    vista = st.radio("Vista de daños", ["Reportes públicos de INDECI", "Indicadores de daños"],
                     horizontal=True, key="vista_danos")
    cantidad = "{:,.0f}".format
    if vista == "Reportes públicos de INDECI":
        st.markdown(f"Lectura del [listado público de INDECI]({INDECI}). Se seleccionan enlaces sobre lluvias, inundaciones, huaicos y fenómenos afines.")
        st.caption("La consulta cubre la página visible. Puede incluir varias actualizaciones de una emergencia. El departamento se infiere del enlace.")
        if st.button("Consultar reportes"):
            st.session_state["ver_reportes"] = True
        tabla = None
        if st.session_state.get("ver_reportes"):
            try:
                tabla = reportes_cache()
            except requests.RequestException:
                st.error("No se pudo consultar INDECI. Vuelve a intentar en unos minutos.")
        conteo = tabla.groupby("Departamento inferido").size() if tabla is not None else pd.Series(dtype=float)
        detalle = panel_mapa(DATOS, conteo, "Reportes", cantidad, "reportes", colores=ALERTA)
        if tabla is not None:
            sin_ubicar = int(tabla["Departamento inferido"].eq("Por verificar").sum())
            if region != "Todos":
                tabla = tabla.loc[tabla["Departamento inferido"].eq(region)]
            with detalle:
                if tabla.empty:
                    st.info("No se encontraron enlaces para esta selección en la página consultada.")
                else:
                    tipos = tabla.groupby("Tipo").size().reset_index(name="Reportes")
                    st.plotly_chart(px.bar(tipos, x="Tipo", y="Reportes", color_discrete_sequence=[ARCILLA]),
                                    width="stretch")
            if sin_ubicar:
                st.caption(f"{sin_ubicar} reporte(s) sin departamento identificado no aparecen en el mapa.")
            st.dataframe(tabla, column_config={"Fuente": st.column_config.LinkColumn()}, hide_index=True, width="stretch")
    else:
        st.write("Carga cifras revisadas de reportes oficiales. Usa una fila por evento, departamento, indicador y unidad.")
        st.download_button("Descargar plantilla de daños", (DATOS / "plantilla_danos.csv").read_bytes(),
                           "plantilla_danos.csv", "text/csv")
        archivo = st.file_uploader("CSV de daños verificados", type=["csv"], key="archivo_danos")
        
        if archivo is None:
            st.caption("Ejemplo inicial: evaluación preliminar del huaico de Manitea, Cusco. Cobertura de un solo evento.")
            archivo = DATOS / "danos_manitea.csv"
        else:
            archivo.seek(0)

        try:
            datos = cargar_danos(archivo)
        except (ValueError, KeyError) as error:
            st.error(str(error))
            st.stop()

        # Conservar todos los registros para los gráficos comparativos
        datos_completos = datos.copy()

        # Mapa de daños de la versión main
        datos["Año"] = datos["fecha"].dt.year
        ano_danos = st.selectbox(
            "Año del registro de daños",
            sorted(datos["Año"].unique(), reverse=True)
        )
        datos_mapa = datos.loc[datos["Año"].eq(ano_danos)]

        opciones = list(datos_mapa.groupby(["indicador", "unidad"]).groups)
        if opciones:
            indicador, unidad = st.selectbox(
                "Indicador que colorea el mapa",
                opciones,
                format_func=lambda o: f"{o[0]} ({o[1]})"
            )
            elegidos = datos_mapa.loc[
                datos_mapa["indicador"].eq(indicador)
                & datos_mapa["unidad"].eq(unidad)
            ]
            detalle = panel_mapa(
                DATOS,
                elegidos.groupby("Departamento")["valor"].sum(),
                f"{indicador} ({unidad})",
                cantidad,
                "danos",
                colores=ALERTA
            )
            with detalle:
                st.dataframe(
                    datos_mapa.groupby(["indicador", "unidad"], as_index=False)["valor"].sum(),
                    hide_index=True,
                    width="stretch"
                )

        # Gráficos comparativos de 2017 y escenario 2026
        datos = datos_completos.copy()

        if region != "Todos":
            datos = datos.loc[datos["Departamento"].eq(region)]

        if datos.empty:
            st.info("El archivo no contiene cifras para esta selección.")
        else:
            nombres_serie = {
                "NINO_COSTERO_2017": "Histórico 2017",
                "ESCENARIO_DEMOGRAFICO_2026": "Escenario demográfico 2026",
            }
            datos["Serie"] = datos["id_evento"].map(nombres_serie).fillna(datos["id_evento"])

            st.caption(
                "El escenario demográfico 2026 conserva la tasa de afectación de 2017 "
                "y la ajusta por la población proyectada por INEI. Es una referencia ilustrativa, "
                "no una predicción oficial de daños. La agricultura se presenta solo como dato histórico 2017."
            )

            tab_damnificados, tab_afectados, tab_agricultura = st.tabs(
                ["Damnificados", "Afectados", "Agricultura 2017"]
            )

            with tab_damnificados:
                grafico_d = datos.loc[datos["indicador"].eq("Damnificados")]
                if not grafico_d.empty:
                    fig_d = px.bar(
                        grafico_d, x="valor", y="Departamento", color="Serie",
                        barmode="group", orientation="h",
                        labels={"valor": "Personas", "Departamento": "Departamento", "Serie": "Escenario"},
                        title="Damnificados: histórico 2017 vs escenario demográfico 2026",
                        category_orders={"Serie": ["Histórico 2017", "Escenario demográfico 2026"]},
                    )
                    fig_d.update_yaxes(autorange="reversed", title=None)
                    fig_d.update_layout(height=500, legend_title=None)
                    st.plotly_chart(fig_d, width="stretch")
                else:
                    st.info("No hay registros de damnificados.")

            with tab_afectados:
                grafico_a = datos.loc[datos["indicador"].eq("Afectados")]
                if not grafico_a.empty:
                    fig_a = px.bar(
                        grafico_a, x="valor", y="Departamento", color="Serie",
                        barmode="group", orientation="h",
                        labels={"valor": "Personas", "Departamento": "Departamento", "Serie": "Escenario"},
                        title="Personas afectadas: histórico 2017 vs escenario demográfico 2026",
                        category_orders={"Serie": ["Histórico 2017", "Escenario demográfico 2026"]},
                    )
                    fig_a.update_yaxes(autorange="reversed", title=None)
                    fig_a.update_layout(height=500, legend_title=None)
                    st.plotly_chart(fig_a, width="stretch")
                else:
                    st.info("No hay registros de personas afectadas.")

            with tab_agricultura:
                agricola = datos.loc[
                    datos["id_evento"].eq("NINO_COSTERO_2017")
                    & datos["indicador"].isin(["Cultivos afectados", "Cultivos perdidos"])
                ]
                if not agricola.empty:
                    fig_ag = px.bar(
                        agricola, x="valor", y="Departamento", color="indicador",
                        barmode="group", orientation="h",
                        labels={"valor": "Hectáreas", "Departamento": "Departamento", "indicador": "Indicador"},
                        title="Daños agrícolas registrados en 2017",
                        category_orders={"indicador": ["Cultivos afectados", "Cultivos perdidos"]},
                    )
                    fig_ag.update_yaxes(autorange="reversed", title=None)
                    fig_ag.update_layout(height=500, legend_title=None)
                    st.plotly_chart(fig_ag, width="stretch")
                else:
                    st.info("No hay registros agrícolas históricos.")

            st.subheader("Resumen de indicadores")
            tabla = datos.groupby(
                ["id_evento", "indicador", "unidad"], as_index=False
            )["valor"].sum()
            st.dataframe(tabla, hide_index=True, width="stretch")

            st.subheader("Registros y fuentes")
            st.dataframe(
                datos.drop(columns=["Serie"]),
                column_config={"fuente": st.column_config.LinkColumn()},
                hide_index=True,
                width="stretch"
            ) 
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
        panel_mapa(DATOS, pd.Series(dtype=float), "Cumplimiento de metas", porcentaje, "metas")
        st.info("Sin datos de efectividad física. Los CSV del MEF aportan montos y la muestra de INDECI aporta cifras de daños. Para calcular la métrica se requieren metas programadas y resultados verificados.")
        st.stop()
    archivo.seek(0)
    try:
        metas = cargar_metas(archivo)
    except ValueError as error:
        st.error(str(error))
        st.stop()
    ano = st.selectbox("Año de evaluación", sorted(metas["ano"].unique(), reverse=True))
    metas = metas.loc[metas["ano"].eq(ano)]
    funcion = st.selectbox("Función de la intervención", ["Todas", *sorted(metas["funcion"].unique())])
    if funcion != "Todas":
        metas = metas.loc[metas["funcion"].eq(funcion)]
    opciones = list(metas.groupby(["indicador", "unidad"]).groups)
    indicador, unidad = st.selectbox("Indicador y unidad", opciones, format_func=lambda opcion: f"{opcion[0]} ({opcion[1]})")
    metas = metas.loc[metas["indicador"].eq(indicador) & metas["unidad"].eq(unidad)]
    sumas = metas.groupby("Departamento")[["meta_programada", "resultado_verificado"]].sum()
    detalle = panel_mapa(DATOS, 100 * sumas["resultado_verificado"] / sumas["meta_programada"],
                         "Cumplimiento de metas", porcentaje, "metas")
    if region != "Todos":
        metas = metas.loc[metas["Departamento"].eq(region)]
    if metas.empty:
        with detalle:
            st.info("El archivo no contiene metas físicas para esta selección.")
        st.stop()
    programado = metas["meta_programada"].sum()
    logrado = metas["resultado_verificado"].sum()
    meta, resultado, cumplimiento = detalle.columns(3)
    meta.metric(f"Meta programada ({unidad})", f"{programado:g}")
    resultado.metric(f"Resultado verificado ({unidad})", f"{logrado:g}")
    cumplimiento.metric("Cumplimiento de metas", porcentaje(100 * logrado / programado))
    st.caption("El total divide la suma de resultados entre la suma de metas. El 100 % indica cumplimiento de la meta y los valores superiores indican que se superó.")
    st.dataframe(metas, column_config={"fuente": st.column_config.LinkColumn()}, hide_index=True, width="stretch")
    st.download_button("Descargar cumplimiento", csv_descarga(metas), "cumplimiento-metas.csv", "text/csv")

else:
    st.header("Cómo interpretar el tablero")
    try:
        registros = presupuesto(2026).groupby("Departamento de la meta").size()
    except (OSError, ValueError, KeyError):
        registros = pd.Series(dtype=float)
    detalle = panel_mapa(DATOS, registros, "Registros de gasto 2026", "{:,.0f}".format,
                         "cobertura", colores=MONTO)
    with detalle:
        st.markdown(
            "**El mapa como filtro.** El departamento elegido se aplica a todas las vistas. "
            "El gris indica que no hay dato, no que el valor sea cero.\n\n"
            "**Nivel de detalle.** Las lluvias llegan a provincia. El gasto temático, los daños y las "
            "metas llegan a departamento. La exploración del MEF muestra provincias si el archivo las trae."
        )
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
