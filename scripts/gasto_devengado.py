"""
Gasto Devengado (MEF, Datos Abiertos) - extracción por API (v3).

Solo usa la librería estándar de Python 3.

Los CSV se guardan en la misma carpeta que este archivo.

Uso (desde la carpeta donde guardaste este archivo):

    # El programa pregunta el año y la cantidad de filas
    python gasto_devengado_v3.py

    # O indícalos directamente
    python gasto_devengado_v3.py --anio 2019 --max 500

    # Todas las filas del año (puede tardar mucho)
    python gasto_devengado_v3.py --anio 2019 --max 0

    # Búsqueda de texto en el servidor
    python gasto_devengado_v3.py --anio 2023 --q LIMA --max 5000

    # Filtro por columna exacta (sin probar contra esta API; ver nota)
    python gasto_devengado_v3.py --anio 2023 --filters "{\\"SECTOR\\": \\"05\\"}" --max 5000

    # Solo algunas columnas (sin probar contra esta API; ver nota)
    python gasto_devengado_v3.py --anio 2023 --campos ANO_EJE,SECTOR,PLIEGO --max 1000

Nota: la API del MEF no es CKAN estándar. `limit`, `offset` y `q` están
en el ejemplo original; `filters` y `fields` son parámetros típicos de
datastore_search y pueden o no estar soportados.
"""

import argparse
import csv
import http.client
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

API_URL = "https://api.datosabiertos.mef.gob.pe/DatosAbiertos/v1/datastore_search"
UA = {"User-Agent": "Mozilla/5.0"}
# Archivo del portal: se usa para los años sin resource_id (2027 en adelante).
CSV_URL = "https://fs.datosabiertos.mef.gob.pe/datastorefiles/{anio}-Gasto-Devengado-Mensual.csv"

# Un resource_id por año (se ve en la URL de cada recurso del portal).
RECURSOS = {
    2012: "8de5683a-96db-4fbf-9133-a71219593f4c",
    2013: "e1ad0700-4141-4b88-a9f0-18b2c6722f54",
    2014: "95d36a74-6072-41fa-a5c2-a5cff1494502",
    2015: "d566c0e9-c75c-4518-8e55-f55da51fedb0",
    2016: "7df3de18-f838-401f-acf9-9f52b413b91f",
    2017: "aebf4911-d0c9-4dfb-a842-14d5a80fdc72",
    2018: "f9735158-198b-4262-9441-83bb06a03fe7",
    2019: "4bbc3f9d-1d37-4983-a1a0-7ad2c6b02744",
    2020: "76f772c2-23f5-4706-b9e6-9d192c2b1d1e",
    2021: "1d912e83-17d5-46da-82e2-bbbefd3074d6",
    2022: "1adaec22-308f-4396-8f71-9ecc481c930b",
    2023: "c28a4a61-8813-414c-ab72-44fd888292d4",
    2024: "0d38c6bd-8f1b-474d-ade3-32c97260f78a",
    2025: "8a5a9a6f-1702-4329-8730-67f46e2de2a8",  # mensual
    2026: "c698c1cd-30f5-4a63-8a77-39484bab1f58",  # mensual
}

ERRORES_RED = (OSError, http.client.HTTPException)  # incluye TimeoutError


def obtener_pagina(resource_id, offset, limit, q=None, filters=None, campos=None,
                   timeout=180, reintentos=4):
    params = {"resource_id": resource_id, "limit": limit, "offset": offset}
    if q:
        params["q"] = q
    if filters:
        params["filters"] = filters      # texto JSON, p. ej. {"SECTOR": "05"}
    if campos:
        params["fields"] = campos        # "COL1,COL2,COL3"
    req = urllib.request.Request(f"{API_URL}?{urllib.parse.urlencode(params)}", headers=UA)

    for intento in range(1, reintentos + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except ERRORES_RED as e:
            if intento == reintentos:
                raise
            espera = 5 * intento
            print(f"  [{type(e).__name__}] reintento {intento}/{reintentos - 1} en {espera}s")
            time.sleep(espera)


def extraer_csv(anio, ruta, q, filters, campos, max_registros, timeout):
    """Lee el CSV del portal línea por línea y se detiene al llegar al máximo."""
    url = CSV_URL.format(anio=anio)
    print(f"Leyendo el archivo del portal: {url}")
    filtros = json.loads(filters) if filters else {}
    parcial = ruta + ".part"  # se renombra solo si todo sale bien
    total, leidos = 0, 0

    def lineas(resp):
        nonlocal leidos
        for cruda in resp:
            leidos += len(cruda)
            try:
                yield cruda.decode("utf-8-sig")
            except UnicodeDecodeError:
                yield cruda.decode("latin-1")

    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            lector = csv.DictReader(lineas(resp))
            nombres = lector.fieldnames or []
            if "ANO_EJE" not in nombres:
                raise SystemExit("El portal no devolvió el CSV esperado. No se creó ningún archivo.")
            columnas = [c.strip() for c in campos.split(",")] if campos else nombres
            faltan = [c for c in [*columnas, *filtros] if c not in nombres]
            if faltan:
                raise SystemExit(f"Columnas que no existen: {faltan}. Disponibles: {nombres}")

            with open(parcial, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=columnas, extrasaction="ignore")
                writer.writeheader()
                for fila in lector:
                    if q and not any(q.lower() in str(v).lower() for v in fila.values()):
                        continue
                    if any(fila[c] != str(v) for c, v in filtros.items()):
                        continue
                    writer.writerow(fila)
                    total += 1
                    if total % 1000 == 0:
                        print(f"  {total:,} registros...", flush=True)
                    if max_registros is not None and total >= max_registros:
                        break
                else:  # se leyó hasta el final: comprobar que no se cortó
                    esperado = resp.headers.get("Content-Length")
                    if esperado and leidos < int(esperado):
                        raise SystemExit("La descarga se cortó. Vuelve a ejecutar el programa.")

        if total:
            os.replace(parcial, ruta)
            print(f"\nListo: {total:,} registros guardados en {ruta}")
        else:
            print("\nEl archivo no tiene filas que cumplan lo pedido. No se creó ningún CSV.")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise SystemExit(f"El MEF todavía no ha publicado el archivo de {anio}.")
        raise SystemExit(f"El portal respondió con un error: {e}")
    except ERRORES_RED as e:
        raise SystemExit(f"No se pudo descargar o guardar el archivo: {e}")
    finally:
        if os.path.exists(parcial):
            os.remove(parcial)


def extraer(anio, ruta, page_size, q, filters, campos, max_registros, timeout):
    if anio < min(RECURSOS):
        raise SystemExit(f"Solo hay datos desde {min(RECURSOS)}.")
    if anio not in RECURSOS:  # año nuevo: se lee directamente el archivo del portal
        extraer_csv(anio, ruta, q, filters, campos, max_registros, timeout)
        return
    rid = RECURSOS[anio]
    if filters:
        json.loads(filters)  # falla pronto si el JSON está mal escrito

    total, offset, columnas, writer, f = 0, 0, None, None, None
    try:
        while True:
            limite = page_size
            if max_registros is not None:
                limite = min(page_size, max_registros - total)  # no pide de más

            data = obtener_pagina(rid, offset, limite, q, filters, campos, timeout)

            if offset == 0:  # info útil de diagnóstico (p. ej. total de filas)
                extra = {k: v for k, v in data.items() if k != "records"}
                print("Respuesta (sin records):", str(extra)[:300], "\n")

            pagina = data.get("records") or []  # la API devuelve null al final
            if not pagina:
                break
            if max_registros is not None:
                pagina = pagina[: max_registros - total]

            if writer is None:
                # El archivo se crea recién cuando hay datos.
                f = open(ruta, "w", newline="", encoding="utf-8-sig")
                columnas = list(pagina[0].keys())
                writer = csv.DictWriter(f, fieldnames=columnas, extrasaction="ignore")
                writer.writeheader()
                print(f"Columnas ({len(columnas)}): {', '.join(columnas)}\n")

            writer.writerows({c: r.get(c, "") for c in columnas} for r in pagina)
            total += len(pagina)
            offset += len(pagina)  # avanza por lo realmente recibido

            if total % 1000 < len(pagina):
                print(f"  {total:,} registros...", flush=True)
            if max_registros is not None and total >= max_registros:
                break
    finally:
        if f:
            f.close()

    if total == 0:
        print("\nNo llegaron filas y no se creó ningún archivo. "
              "Revisa la respuesta de arriba y los filtros usados.")
    else:
        print(f"\nListo: {total:,} registros guardados en {ruta}")


def preguntar_anio():
    while True:
        texto = input(f"¿Qué año? ({min(RECURSOS)} en adelante): ").strip()
        if texto.isdecimal() and int(texto) >= min(RECURSOS):
            return int(texto)
        print("  Ese año no está disponible.")


def preguntar_filas():
    while True:
        texto = input("¿Cuántas filas? (0 = todas): ").strip()
        if texto.isdecimal():
            return int(texto)
        print("  Escribe un número entero, sin comas ni puntos.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Gasto Devengado MEF por API")
    ap.add_argument("--anio", type=int, help="año a descargar")
    ap.add_argument("--q", help="búsqueda de texto en el servidor")
    ap.add_argument("--filters", help='filtro JSON, p. ej. "{\\"SECTOR\\": \\"05\\"}"')
    ap.add_argument("--campos", help="columnas a traer, separadas por coma")
    ap.add_argument("--max", type=int, dest="max_registros",
                    help="máximo de filas (0 = todas)")
    ap.add_argument("--page-size", type=int, default=25)
    ap.add_argument("--timeout", type=int, default=180, help="segundos por petición")
    ap.add_argument("--salida", help="nombre del CSV de salida")
    a = ap.parse_args()

    anio = a.anio if a.anio is not None else preguntar_anio()
    filas = a.max_registros if a.max_registros is not None else preguntar_filas()
    if filas < 0 or a.page_size < 1:
        ap.error("--max no puede ser negativo y --page-size debe ser mayor que 0")

    # Los CSV se guardan en la carpeta del script, se ejecute desde donde se ejecute.
    carpeta = os.path.dirname(os.path.abspath(__file__))
    salida = os.path.join(carpeta, a.salida or f"Gasto_Devengado_{anio}.csv")
    extraer(anio, salida, a.page_size, a.q, a.filters, a.campos,
            filas or None, a.timeout)
