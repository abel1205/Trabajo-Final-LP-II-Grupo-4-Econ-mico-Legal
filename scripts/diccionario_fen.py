"""
Obtiene el diccionario de datos del Gasto de Emergencias FEN (MEF)
usando la API de Datos Abiertos.

Nota: esta API NO sigue el formato CKAN estándar. Los registros vienen en
data["records"] (nivel superior), no en data["result"]["records"].
Solo usa la librería estándar de Python 3.
"""

import argparse
import csv
import os
import json
import urllib.parse
import urllib.request

API_URL = "https://api.datosabiertos.mef.gob.pe/DatosAbiertos/v1/datastore_search"
RESOURCE_ID = "22b9a8c1-0a0a-4fc6-88cc-a1a75d92609d"
COLUMNAS = ["VARIABLE", "TIPO_DATO", "DESCRIPCION"]
PAGE_SIZE = 25


def obtener_pagina(offset, limit=PAGE_SIZE):
    params = urllib.parse.urlencode(
        {"resource_id": RESOURCE_ID, "limit": limit, "offset": offset}
    )
    req = urllib.request.Request(
        f"{API_URL}?{params}", headers={"User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def obtener_diccionario():
    registros, offset = [], 0
    while True:
        data = obtener_pagina(offset)
        pagina = data.get("records") or []  # la API devuelve null al final
        registros.extend(pagina)
        if len(pagina) < PAGE_SIZE:  # página incompleta o vacía = fin
            break
        offset += PAGE_SIZE

    # Los campos llegan en orden variable: se normalizan
    return [{c: r.get(c, "") for c in COLUMNAS} for r in registros]


def guardar_csv(registros, ruta="Gasto_Emergencias_FEN_Diccionario.csv"):
    with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS)
        w.writeheader()
        w.writerows(registros)
    print(f"Guardado en {ruta}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Diccionario MEF de Gasto de Emergencias FEN")
    parser.add_argument("--salida", default="Gasto_Emergencias_FEN_Diccionario.csv", help="ruta del CSV de salida")
    args = parser.parse_args()
    registros = obtener_diccionario()
    print(f"Registros obtenidos: {len(registros)}\n")

    for r in registros:
        print(f"{r['VARIABLE']:<28} {r['TIPO_DATO']:<10} {r['DESCRIPCION']}")

    os.makedirs(os.path.dirname(os.path.abspath(args.salida)), exist_ok=True)
    guardar_csv(registros, args.salida)

    # Opcional: con pandas
    # import pandas as pd
    # df = pd.DataFrame(registros)
    # print(df)
