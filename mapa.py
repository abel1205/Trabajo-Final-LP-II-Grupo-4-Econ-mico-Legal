"""Mapa interactivo que sirve de filtro territorial para todo el tablero.

El departamento elegido vive en st.session_state["region"], la misma clave del
selector lateral: hacer clic en el mapa o usar el selector da el mismo resultado.
"""
import json
import unicodedata

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

from fuentes import DEPARTAMENTOS

TODOS = "Todos"
REPO = "https://raw.githubusercontent.com/juaneladio/peru-geojson/master/"
TINTA, PETROLEO, PIZARRA, ARCILLA = "#16243A", "#0F6B6B", "#9AA7B5", "#B5533C"
SIN_DATO = "#E6EAEE"
AVANCE = [ARCILLA, "#E3C9A8", PETROLEO]  # poco avance -> mucho avance
MONTO = ["#D5E7E6", PETROLEO, TINTA]
LLUVIA = ["#DCE8F2", "#3D6F99", TINTA]
ALERTA = ["#F2DDD6", ARCILLA, "#6B2A1C"]


def normalizar(texto):
    """'Áncash' -> 'ANCASH'. Permite unir los datos con el mapa."""
    texto = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    texto = " ".join(texto.upper().split())
    return "CALLAO" if "CALLAO" in texto else texto


NOMBRES = {normalizar(n): n for n in DEPARTAMENTOS.values()}


@st.cache_data(show_spinner="Cargando el mapa...")
def cargar_geo(carpeta, nivel):
    ruta = carpeta / f"peru_{nivel}_simple.geojson"
    if not ruta.exists():
        respuesta = requests.get(REPO + ruta.name, timeout=30)
        respuesta.raise_for_status()
        ruta.write_bytes(respuesta.content)
    geo = json.loads(ruta.read_text(encoding="utf-8"))
    for zona in geo["features"]:
        p = zona["properties"]
        zona["id"] = normalizar(p["NOMBPROV"] if nivel == "provincial" else p["NOMBDEP"])
        p["departamento"] = normalizar(p["FIRST_NOMB"] if nivel == "provincial" else p["NOMBDEP"])
    return geo


def geo_provincias(carpeta, departamento):
    geo = cargar_geo(carpeta, "provincial")
    clave = normalizar(departamento)
    return {"type": "FeatureCollection",
            "features": [z for z in geo["features"] if z["properties"]["departamento"] == clave]}


def centros_provinciales(carpeta, departamento):
    """Punto central aproximado de cada provincia: {nombre: (latitud, longitud)}."""
    centros = {}
    for zona in geo_provincias(carpeta, departamento)["features"]:
        g = zona["geometry"]
        poligonos = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        anillo = np.array(max((p[0] for p in poligonos), key=len))
        x, y = anillo[:, 0], anillo[:, 1]
        cruz = x[:-1] * y[1:] - x[1:] * y[:-1]
        area = cruz.sum() / 2
        if area:
            lon = ((x[:-1] + x[1:]) * cruz).sum() / (6 * area)
            lat = ((y[:-1] + y[1:]) * cruz).sum() / (6 * area)
        else:
            lon, lat = x.mean(), y.mean()
        centros[zona["id"]] = (float(lat), float(lon))
    return centros


def columna_provincia(datos):
    """Columna de provincia: primero la de la meta, luego la de la ejecutora."""
    candidatas = [c for c in datos.columns
                  if "PROVINCIA" in normalizar(c) and "NOMBRE" in normalizar(c)]
    candidatas.sort(key=lambda c: "META" not in normalizar(c))
    return candidatas[0] if candidatas else None


def _dibujar(geo, valores, etiqueta, formato, clave, al_elegir, elegido, colores, log):
    zonas = [z["id"] for z in geo["features"]]
    valores = pd.to_numeric(valores.reindex(zonas), errors="coerce")
    color = np.log10(valores.clip(lower=1)) if log else valores
    detalle = [[z.title(), "Sin dato" if pd.isna(valores[z]) else formato(valores[z])]
               for z in zonas]
    comunes = dict(geojson=geo, marker_line_color="white", customdata=detalle,
                   hovertemplate=f"<b>%{{customdata[0]}}</b><br>{etiqueta}: "
                                 "%{customdata[1]}<extra></extra>")

    figura = go.Figure(go.Choropleth(
        locations=zonas, z=[0] * len(zonas), showscale=False,
        colorscale=[[0, SIN_DATO], [1, SIN_DATO]], **comunes))
    if color.notna().any():
        barra = dict(thickness=8, len=0.55, outlinewidth=0)
        minimo, maximo = float(color.min()), float(color.max())
        if minimo == maximo:
            minimo, maximo = minimo - 1, maximo
        if log:
            marcas = np.linspace(minimo, maximo, 4)
            barra.update(tickvals=marcas, ticktext=[formato(10 ** m) for m in marcas])
        figura.add_trace(go.Choropleth(
            locations=zonas, z=[None if pd.isna(v) else v for v in color],
            zmin=minimo, zmax=maximo, colorscale=colores, colorbar=barra, **comunes))
    if elegido in zonas:
        figura.add_trace(go.Choropleth(
            geojson=geo, locations=[elegido], z=[0], showscale=False,
            colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]],
            marker_line_color=TINTA, marker_line_width=3, hoverinfo="skip"))
    figura.update_geos(fitbounds="locations", visible=False, projection_type="mercator")
    figura.update_layout(height=500, margin=dict(l=0, r=0, t=0, b=0), dragmode=False,
                         clickmode="event+select", paper_bgcolor="rgba(0,0,0,0)",
                         geo_bgcolor="rgba(0,0,0,0)")

    def al_hacer_clic():
        puntos = st.session_state[clave].selection.points
        if puntos and puntos[0].get("location"):
            al_elegir(puntos[0]["location"])

    st.plotly_chart(figura, key=clave, on_select=al_hacer_clic, selection_mode="points",
                    width="stretch", config={"displayModeBar": False, "scrollZoom": False})


def _ver_pais():
    st.session_state["region"] = TODOS


def panel_mapa(carpeta, valores, etiqueta, formato, clave, colores=AVANCE, log=False):
    """Dibuja el mapa del Perú y devuelve la columna derecha para el detalle.

    'valores' es una serie cuyo índice son nombres de departamento.
    """
    izquierda, derecha = st.columns(2)
    region = st.session_state.get("region", TODOS)
    with izquierda:
        st.markdown(f"**{etiqueta} por departamento**")
        if region == TODOS:
            st.caption("Haz clic en un departamento para filtrar la vista.")
        else:
            st.button(f"Quitar filtro de {region} y ver todo el Perú",
                      on_click=_ver_pais, key=f"pais_{clave}")
        serie = valores.copy()
        serie.index = [normalizar(i) for i in serie.index]

        def elegir(zona):
            if zona in NOMBRES:
                st.session_state["region"] = NOMBRES[zona]

        try:
            _dibujar(cargar_geo(carpeta, "departamental"), serie, etiqueta, formato,
                     f"mapa_{clave}_{region}", elegir,
                     None if region == TODOS else normalizar(region), colores, log)
        except (requests.RequestException, OSError, ValueError) as error:
            st.warning(f"No se pudo cargar el mapa: {error}. Usa el selector lateral.")
    return derecha


def mapa_provincias(carpeta, departamento, valores, etiqueta, formato, clave,
                    colores=AVANCE, log=False):
    """Mapa de provincias. Devuelve la provincia elegida (en mayúsculas) o None.

    'valores' es una serie cuyo índice son nombres de provincia normalizados.
    """
    geo = geo_provincias(carpeta, departamento)
    selector = f"prov_{clave}_{departamento}"
    provincia = st.selectbox(
        f"Provincia de {departamento}", sorted(z["id"] for z in geo["features"]), index=None,
        format_func=str.title, placeholder="Haz clic en el mapa o elige", key=selector)

    def elegir(zona):
        st.session_state[selector] = zona

    _dibujar(geo, valores, etiqueta, formato, f"mapa_{selector}_{provincia}", elegir,
             provincia, colores, log)
    return provincia
