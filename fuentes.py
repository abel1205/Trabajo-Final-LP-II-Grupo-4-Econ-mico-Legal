import re
import unicodedata
from urllib.parse import urljoin, urlsplit

import pandas as pd
import requests
from bs4 import BeautifulSoup

MEF = "https://apps5.mineco.gob.pe/ca_bi/gasto_diario/"
SENAMHI = "https://www.senamhi.gob.pe/?p=aviso-meteorologico"
INDECI = "https://portal.indeci.gob.pe/emergencias/"
METEO = "https://api.open-meteo.com/v1/forecast"

# Nombre departamental por código UBIGEO, en orden del 01 al 25.
DEPARTAMENTOS = {
    f"{i:02d}": nombre
    for i, nombre in enumerate((
        "Amazonas", "Áncash", "Apurímac", "Arequipa", "Ayacucho", "Cajamarca",
        "Callao", "Cusco", "Huancavelica", "Huánuco", "Ica", "Junín",
        "La Libertad", "Lambayeque", "Lima", "Loreto", "Madre de Dios",
        "Moquegua", "Pasco", "Piura", "Puno", "San Martín", "Tacna",
        "Tumbes", "Ucayali",
    ), 1)
}

PUNTOS = {
    "Tumbes": ("Tumbes", -3.57, -80.46),
    "Piura": ("Piura", -5.19, -80.63),
    "Lambayeque": ("Chiclayo", -6.77, -79.84),
    "La Libertad": ("Trujillo", -8.11, -79.03),
    "Áncash": ("Huaraz", -9.53, -77.53),
    "Lima": ("Lima", -12.05, -77.04),
    "Ica": ("Ica", -14.07, -75.73),
    "Amazonas": ("Chachapoyas", -6.23, -77.87),
    "Apurímac": ("Abancay", -13.64, -72.88),
    "Arequipa": ("Arequipa", -16.40, -71.54),
    "Ayacucho": ("Ayacucho", -13.16, -74.22),
    "Cajamarca": ("Cajamarca", -7.16, -78.50),
    "Callao": ("Callao", -12.06, -77.14),
    "Cusco": ("Cusco", -13.52, -71.97),
    "Huancavelica": ("Huancavelica", -12.79, -74.97),
    "Huánuco": ("Huánuco", -9.93, -76.24),
    "Junín": ("Huancayo", -12.07, -75.21),
    "Loreto": ("Iquitos", -3.75, -73.25),
    "Madre de Dios": ("Puerto Maldonado", -12.59, -69.19),
    "Moquegua": ("Moquegua", -17.19, -70.93),
    "Pasco": ("Cerro de Pasco", -10.68, -76.26),
    "Puno": ("Puno", -15.84, -70.02),
    "San Martín": ("Moyobamba", -6.03, -76.97),
    "Tacna": ("Tacna", -18.01, -70.25),
    "Ucayali": ("Pucallpa", -8.38, -74.55),
}

MONTOS = {
    "MARCO_PRESUPUESTAL": "Marco",
    "MONTO_CERTIFICADO": "Certificado",
    "MONTO_COMPROMETIDO_ANUAL": "Comprometido",
    "MONTO_DEVENGADO": "Devengado",
}


def cargar_mef(archivo):
    datos = pd.read_csv(archivo, dtype=str, encoding="utf-8-sig")
    for columna in MONTOS:
        datos[columna] = pd.to_numeric(datos[columna], errors="raise")
        if datos[columna].isna().any():
            raise ValueError(f"Hay montos vacíos en {columna}.")
    codigo = datos["DEPARTAMENTO_META"].fillna("").str.strip().str.zfill(2)
    etiqueta = codigo.map(DEPARTAMENTOS)
    datos["Departamento de la meta"] = etiqueta.fillna("Código sin catálogo: " + codigo)
    return datos.rename(columns=MONTOS)


def resumir(datos, grupo):
    tabla = datos.groupby(grupo, dropna=False)[list(MONTOS.values())].sum().reset_index()
    tabla["Saldo"] = tabla["Marco"] - tabla["Devengado"]
    tabla["Avance (%)"] = 100 * tabla["Devengado"].div(tabla["Marco"].where(tabla["Marco"] > 0))
    compromiso = tabla["Comprometido"].where(tabla["Comprometido"] > 0)
    tabla["Devengado sobre comprometido (%)"] = 100 * tabla["Devengado"].div(compromiso)
    return tabla.sort_values("Devengado", ascending=False)


def pronostico(latitud, longitud):
    respuesta = requests.get(METEO, params={
        "latitude": latitud, "longitude": longitud,
        "daily": "precipitation_sum", "timezone": "America/Lima", "forecast_days": 7,
    }, timeout=12)
    respuesta.raise_for_status()
    diario = respuesta.json()["daily"]
    return pd.DataFrame({"Fecha": pd.to_datetime(diario["time"]), "Lluvia prevista (mm)": diario["precipitation_sum"]})


def sin_tildes(texto):
    return "".join(letra for letra in unicodedata.normalize("NFD", texto.casefold())
                   if unicodedata.category(letra) != "Mn")


def reportes_indeci():
    respuesta = requests.get(INDECI, timeout=15)
    respuesta.raise_for_status()
    pagina = BeautifulSoup(respuesta.content, "html.parser")
    informes = {}
    for enlace in pagina.select("a[href]"):
        url = urlsplit(urljoin(INDECI, enlace["href"]))
        titulo = " ".join(enlace.stripped_strings)
        if url.hostname != "portal.indeci.gob.pe" or not url.path.startswith("/emergencias/reporte-"):
            continue
        if not titulo or "reporte" not in titulo.casefold():
            continue
        slug = url.path.strip("/")
        tipo = next((tipo for termino, tipo in (
            ("lluvia", "Lluvias"), ("inundaci", "Inundación"), ("desborde", "Desborde"),
            ("huaico", "Huaico"), ("huayco", "Huaico"), ("activacion-de-quebrada", "Quebrada"),
        ) if termino in slug), None)
        if tipo is None:
            continue
        region = next((nombre for nombre in DEPARTAMENTOS.values()
                       if slug.endswith("-" + sin_tildes(nombre).replace(" ", "-"))), "Por verificar")
        fecha = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](20\d{2})\b", titulo)
        url_limpia = url._replace(query="", fragment="").geturl()
        informes[url_limpia] = {
            "Fecha del reporte": fecha.group() if fecha else "",
            "Departamento inferido": region, "Tipo": tipo, "Reporte": titulo, "Fuente": url_limpia,
        }
    return pd.DataFrame(informes.values(), columns=[
        "Fecha del reporte", "Departamento inferido", "Tipo", "Reporte", "Fuente"
    ])


def cargar_danos(archivo):
    datos = pd.read_csv(archivo, dtype=str, encoding="utf-8-sig")
    columnas = ["fecha", "ubigeo_departamento", "id_evento", "indicador", "unidad", "valor", "fuente"]
    if not set(columnas).issubset(datos.columns):
        raise ValueError("El CSV debe incluir " + ", ".join(columnas))
    datos = datos[columnas].apply(lambda columna: columna.str.strip())
    if datos.isna().any().any() or datos.eq("").any().any():
        raise ValueError("Completa todos los campos de cada fila.")
    datos["ubigeo_departamento"] = datos["ubigeo_departamento"].str.zfill(2)
    datos["Departamento"] = datos["ubigeo_departamento"].map(DEPARTAMENTOS)
    if datos["Departamento"].isna().any():
        raise ValueError("Hay códigos departamentales fuera del catálogo.")
    datos["fecha"] = pd.to_datetime(datos["fecha"], format="%Y-%m-%d")
    datos["valor"] = pd.to_numeric(datos["valor"])
    if not datos["valor"].between(0, float("inf"), inclusive="left").all():
        raise ValueError("Los valores de daños deben ser finitos y no negativos.")
    if datos.duplicated(["ubigeo_departamento", "id_evento", "indicador", "unidad"]).any():
        raise ValueError("Conserva una sola cifra por departamento, evento, indicador y unidad.")
    return datos


COLUMNAS_METAS = [
    "ano", "ubigeo_departamento", "id_intervencion", "funcion",
    "indicador", "unidad", "meta_programada", "resultado_verificado", "fuente",
]


def cargar_metas(archivo):
    datos = pd.read_csv(archivo, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    if not set(COLUMNAS_METAS).issubset(datos.columns):
        raise ValueError("Usa las columnas de la plantilla de metas físicas.")
    datos = datos[COLUMNAS_METAS].apply(lambda columna: columna.str.strip())
    if datos.eq("").any().any():
        raise ValueError("Completa todos los campos de cada meta física.")
    datos["Departamento"] = datos["ubigeo_departamento"].str.zfill(2).map(DEPARTAMENTOS)
    if datos["Departamento"].isna().any():
        raise ValueError("Hay códigos departamentales fuera del catálogo.")
    if not datos["ano"].str.fullmatch(r"[0-9]{4}").all():
        raise ValueError("Indica el año de evaluación con cuatro dígitos.")
    for columna in ("meta_programada", "resultado_verificado"):
        datos[columna] = pd.to_numeric(datos[columna], errors="raise")
        valido = datos[columna].between(0, float("inf"), inclusive="left")
        if columna == "meta_programada":
            valido &= datos[columna].gt(0)
        if not valido.all():
            raise ValueError(f"Revisa {columna}. La meta debe ser positiva y el resultado puede ser cero.")
    if datos.duplicated(["ano", "Departamento", "id_intervencion", "indicador", "unidad"]).any():
        raise ValueError("Conserva una fila por año, departamento, intervención, indicador y unidad.")
    datos["Cumplimiento (%)"] = 100 * datos["resultado_verificado"].div(datos["meta_programada"])
    return datos
