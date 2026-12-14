"""
Obtiene el diccionario de datos del Gasto Devengado (MEF) y marca las
variables que mencionan temas relacionados con el Fenómeno El Niño (FEN).

Primero usa la API; si no devuelve filas, lee el CSV del portal.
El CSV se guarda en la misma carpeta que este archivo.
Solo usa la librería estándar de Python 3.
"""

import argparse
import csv
import http.client
import io
import json
import os
import re
import unicodedata
import urllib.parse
import urllib.request

API_URL = "https://api.datosabiertos.mef.gob.pe/DatosAbiertos/v1/datastore_search"
RESOURCE_ID = "d2aca9ca-2820-425e-826b-ee3a7a81c113"
CSV_URL = "https://fs.datosabiertos.mef.gob.pe/datastorefiles/Gasto_Devengado_Diccionario.csv"
UA = {"User-Agent": "Mozilla/5.0"}
PAGE_SIZE = 25
SALIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      "Gasto_Devengado_Diccionario.csv")

# Palabras que se buscan (sin tildes y en mayúsculas; NINO cubre "Niño")
PATRON = re.compile(r"\b(FEN|FENOMENO|NINO|LLUVIAS?|EMERGENCIAS?|DESASTRES?|0068)\b")
ERRORES_RED = (OSError, http.client.HTTPException, ValueError)


def descargar(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def desde_api():
    registros, offset = [], 0
    while True:
        params = urllib.parse.urlencode(
            {"resource_id": RESOURCE_ID, "limit": PAGE_SIZE, "offset": offset})
        data = json.loads(descargar(f"{API_URL}?{params}").decode("utf-8"))
        pagina = data.get("records") or []  # la API devuelve null al final
        if not pagina:
            return registros
        registros.extend(pagina)
        offset += len(pagina)


def desde_csv():
    crudo = descargar(CSV_URL)
    try:
        texto = crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = crudo.decode("latin-1")
    cabecera = texto.split("\n", 1)[0]
    separador = ";" if cabecera.count(";") > cabecera.count(",") else ","
    return list(csv.DictReader(io.StringIO(texto, newline=""), delimiter=separador))


def normalizar(texto):
    sin_tildes = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in sin_tildes if not unicodedata.combining(c)).upper()


def main(salida=SALIDA):
    try:
        registros = desde_api()
    except ERRORES_RED as e:
        print(f"La API falló: {e}")
        registros = []
    if not registros:
        print("La API no devolvió filas; se lee el CSV del portal.")
        try:
            registros = desde_csv()
        except ERRORES_RED as e:
            raise SystemExit(f"No se pudo leer el CSV del portal: {e}")
    if not registros:
        raise SystemExit("El diccionario llegó vacío. No se creó ningún archivo.")

    # Las claves llegan en orden variable: VARIABLE y TIPO_DATO van primero
    claves = list(dict.fromkeys(k for r in registros for k in r if k))
    primeras = [c for c in ("VARIABLE", "TIPO_DATO", "DESCRIPCION") if c in claves]
    columnas = primeras + [c for c in claves if c not in primeras]

    os.makedirs(os.path.dirname(os.path.abspath(salida)), exist_ok=True)
    with open(salida, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=columnas, extrasaction="ignore")
        w.writeheader()
        w.writerows(registros)

    print(f"\nVariables del diccionario: {len(registros)}\n")
    for r in registros:
        print(" | ".join(str(r.get(c) or "") for c in columnas))

    relacionadas = [r for r in registros
                    if PATRON.search(normalizar(" ".join(str(r.get(c) or "") for c in columnas)))]
    print(f"\n--- Variables que mencionan temas del FEN: {len(relacionadas)} ---")
    for r in relacionadas:
        print(" | ".join(str(r.get(c) or "") for c in columnas))
    if not relacionadas:
        print("Ninguna descripción menciona FEN, lluvias, emergencias ni desastres.")

    print(f"\nGuardado en {salida}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Diccionario MEF de Gasto Devengado")
    parser.add_argument("--salida", default=SALIDA, help="ruta del CSV de salida")
    main(parser.parse_args().salida)
