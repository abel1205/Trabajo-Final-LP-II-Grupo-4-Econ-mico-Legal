#!/usr/bin/env python3
"""Extrae archivos focalizados en el Fenómeno El Niño desde el catálogo MEF.

No descarga el dataset general de presupuesto. Consulta los dos conjuntos
temáticos del MEF y usa datastore_search cuando el recurso está disponible;
si no está indexado, descarga el CSV focalizado que el propio catálogo enlaza.
También crea un comparativo compacto con cifras oficiales publicadas para
2017 y el presupuesto proyectado 2027.
"""
from __future__ import annotations

import argparse
import json
import logging
import re
from pathlib import Path
from typing import Any

import pandas as pd
import requests

CATALOG_DETAIL_URL = (
    "https://datosabiertos.mef.gob.pe/Rest/PortalWebDatasetDetalle/v1.0/getDatasetDetalle"
)
DATASTORE_SEARCH_URL = (
    "https://api.datosabiertos.mef.gob.pe/DatosAbiertos/v1/datastore_search"
)
DATASET_HISTORIC = "intervenciones-periodo-de-lluvias-2015-2016-y-fenomeno-el-nino"
DATASET_FEN = "ejecucion-del-gasto-de-emergencias-fen"
DEFAULT_YEARS = [2015, 2016, 2017, 2025, 2026, 2027]
DATA_DIR = Path(__file__).resolve().parent.parent / "datos"
PAGE_SIZE = 5000
TIMEOUT = (15, 90)
LOG = logging.getLogger("extraccion_fen_mef")

MEF_2017_REPORT = (
    "https://cdn.www.gob.pe/uploads/document/file/7378537/"
    "6293220-informe-de-desempeno-del-programa-presupuestal-0068_26-09-18.pdf"
)
MEF_2027_GUIDE = "https://www.mef.gob.pe/pl-guia-presupuesto-publico-2027/index.html"


def get_resources(session: requests.Session, dataset_slug: str) -> list[dict[str, Any]]:
    """Lee recursos del catálogo REST actual del MEF (no usa CKAN package_show)."""
    try:
        response = session.post(
            CATALOG_DETAIL_URL, json={"dataset": dataset_slug}, timeout=TIMEOUT
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise RuntimeError(f"No se pudo consultar catálogo MEF {dataset_slug}: {exc}") from exc

    def locate(node: Any) -> list[dict[str, Any]]:
        if isinstance(node, dict):
            resources = node.get("resources")
            if isinstance(resources, list):
                return resources
            for child in node.values():
                found = locate(child)
                if found:
                    return found
        elif isinstance(node, list):
            for child in node:
                found = locate(child)
                if found:
                    return found
        return []

    results = []
    for resource in locate(payload):
        resource_id = resource.get("resource_id") or resource.get("id")
        if not resource_id:
            continue
        url = resource.get("resource_url") or resource.get("url") or ""
        name = next((resource.get(key) for key in
                     ("name", "resource_name", "resource_title", "title", "filename", "nombre")
                     if resource.get(key)), Path(url.split("?")[0]).name)
        results.append({**resource, "id": resource_id, "name": name, "url": url})
    if not results:
        raise RuntimeError(f"El catálogo no devolvió recursos para {dataset_slug}")
    return results


def get_json_records(session: requests.Session, resource_id: str) -> tuple[pd.DataFrame, str]:
    """Obtiene filas y estado por API, distinguiendo vacío de error de conexión."""
    rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        try:
            response = session.get(
                DATASTORE_SEARCH_URL,
                params={"resource_id": resource_id, "limit": PAGE_SIZE, "offset": offset},
                timeout=TIMEOUT,
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            LOG.warning("API de filas no disponible para %s: %s", resource_id, exc)
            return pd.DataFrame(), f"API datastore_search falló: {exc}"
        if payload.get("oCod") or payload.get("sucess") == "false":
            reason = f"API datastore_search rechazó el recurso: {payload.get('oDes')}"
            LOG.warning("%s (%s)", reason, resource_id)
            return pd.DataFrame(), reason
        page = payload.get("records") or []
        if not page:
            break
        rows.extend(page)
        offset += len(page)
        total = pd.to_numeric(payload.get("result", {}).get("include_total"), errors="coerce")
        if len(page) < PAGE_SIZE or (pd.notna(total) and offset >= int(total)):
            break
    if not rows:
        return pd.DataFrame(), "datastore_search respondió sin filas"
    return pd.DataFrame.from_records(rows), "datastore_search devolvió filas"


def get_focused_resource(session: requests.Session, resource: dict[str, Any]) -> tuple[pd.DataFrame, str, str]:
    """Prefiere datastore_search; usa el CSV sólo si el recurso no está en el datastore."""
    data, api_status = get_json_records(session, resource["id"])
    if not data.empty:
        return data, "API datastore_search", api_status
    url = resource.get("url")
    if not url:
        return data, "sin datos publicados", api_status
    try:
        response = session.get(url, timeout=TIMEOUT)
        response.raise_for_status()
        from io import BytesIO
        data = pd.read_csv(BytesIO(response.content), encoding="utf-8-sig", low_memory=False)
        return data, "CSV focalizado enlazado por catálogo MEF", api_status
    except (requests.RequestException, ValueError, pd.errors.ParserError) as exc:
        raise RuntimeError(f"No se pudo leer el recurso focalizado {resource['name']}: {exc}") from exc


def year_from_resource(resource: dict[str, Any]) -> int | None:
    text = f"{resource.get('name', '')} {resource.get('url', '')}"
    found = re.search(r"(?<!\d)(20\d{2})(?!\d)", text)
    return int(found.group(1)) if found else None


def write_historical_2017(path: Path) -> None:
    """Registra cifras MEF del reporte 2017, sin fingir que son filas de API."""
    data = [
        {
            "anio": 2017, "programa_codigo": "008", "programa": "Programa presupuestal 008",
            "actividad_codigo": "5005978", "actividad": "Atención frente a lluvias y peligros asociados",
            "alcance": "Actividad creada para la respuesta frente al evento Niño Costero/lluvias; focalizada, aunque su nombre cubre peligros asociados",
            "PIA_S/": 0, "PIM_S/": 1_470_000_000, "devengado_S/": 1_246_000_000,
            "ejecucion_pct": 84.7, "unidad": "millones de soles, cifras redondeadas por el informe",
            "fuente": MEF_2017_REPORT,
        },
        {
            "anio": 2017, "programa_codigo": "0068",
            "programa": "Reducción de Vulnerabilidad y Atención de Emergencias por Desastres",
            "actividad_codigo": "", "actividad": "Programa completo",
            "alcance": "Referencia amplia: incluye FEN, gestión del riesgo, otras emergencias y reconstrucción; no es exclusivo del FEN",
            "PIA_S/": 748_200_000, "PIM_S/": 4_360_500_000, "devengado_S/": 2_977_500_000,
            "ejecucion_pct": 68.3, "unidad": "millones de soles, cifras redondeadas por el informe",
            "fuente": MEF_2017_REPORT,
        },
    ]
    pd.DataFrame(data).to_csv(path, index=False, encoding="utf-8-sig")


def summarize_historic_fen(year: int, data: pd.DataFrame, resource_id: str) -> dict[str, Any]:
    """Suma los montos reportados en el recurso temático mensual de 2015/2016."""
    def total(column: str) -> float | None:
        if column not in data:
            return None
        return float(pd.to_numeric(data[column], errors="coerce").fillna(0).sum())

    return {
        "anio": year,
        "medida": "Recurso MEF de intervenciones de lluvias y FEN 2015-2016",
        "PIA_S/": None,
        "PIM_S/": None,
        "asignacion_reportada_S/": total("ASIGNACION_PRESUPUESTARIA"),
        "marco_autorizado_S/": None,
        "monto_proyecto_S/": None,
        "devengado_S/": total("MONTO_DEVENGADO"),
        "alcance": "Suma del recurso temático; ASIGNACION_PRESUPUESTARIA no identifica PIA/PIM",
        "unidad": "soles corrientes reportados por el MEF",
        "fuente": f"Catálogo MEF, resource {resource_id}",
    }


def summarize_2026_fen(data: pd.DataFrame, resource_id: str) -> list[dict[str, Any]]:
    """Resume el recurso temático y la actividad con mención explícita FEN."""
    if data.empty:
        return []
    numeric = ["MARCO_PRESUPUESTAL", "MONTO_DEVENGADO"]
    for col in numeric:
        if col not in data:
            data[col] = 0
        data[col] = pd.to_numeric(data[col], errors="coerce").fillna(0)
    exact = data.get("ACTIVIDAD_ACCION_OBRA_NOMBRE", pd.Series("", index=data.index))
    direct = data[exact.fillna("").str.contains("INTERVENCIONES EXTRAORDINARIAS", case=False, regex=False)]
    return [
        {
            "anio": 2026, "medida": "Marco presupuestal del conjunto temático Ejecución del Gasto de Emergencias - FEN",
            "PIA_S/": None, "PIM_S/": None,
            "asignacion_reportada_S/": None,
            "marco_autorizado_S/": float(data["MARCO_PRESUPUESTAL"].sum()),
            "monto_proyecto_S/": None,
            "devengado_S/": float(data["MONTO_DEVENGADO"].sum()),
            "alcance": "Todas las intervenciones del conjunto temático; MARCO_PRESUPUESTAL es monto autorizado por dispositivos legales, no PIA",
            "unidad": "soles corrientes reportados por el MEF",
            "fuente": f"API MEF datastore_search; resource {resource_id}",
        },
        {
            "anio": 2026, "medida": "Actividad explícita: Intervenciones extraordinarias del Fenómeno El Niño - FEN",
            "PIA_S/": None, "PIM_S/": None,
            "asignacion_reportada_S/": None,
            "marco_autorizado_S/": float(direct["MARCO_PRESUPUESTAL"].sum()),
            "monto_proyecto_S/": None,
            "devengado_S/": float(direct["MONTO_DEVENGADO"].sum()),
            "alcance": "Sólo las filas con esa actividad presupuestal; el dataset también contiene otras intervenciones del FEN",
            "unidad": "soles corrientes reportados por el MEF",
            "fuente": f"API MEF datastore_search; resource {resource_id}",
        },
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--years", nargs="+", type=int, default=DEFAULT_YEARS,
                        help="Años de los recursos focalizados (2015, 2016, 2025, 2026); 2017/2027 generan resumen oficial")
    parser.add_argument("--output-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--list-resources", action="store_true", help="Mostrar recursos FEN disponibles y salir")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": "dashboard-efen-mef/1.0"})
    try:
        historic = get_resources(session, DATASET_HISTORIC)
        current = get_resources(session, DATASET_FEN)
        resources = [(historic, {2015, 2016}), (current, {2025, 2026})]
        selected = []
        for group, valid_years in resources:
            selected.extend(r for r in group if year_from_resource(r) in valid_years.intersection(args.years))
        if args.list_resources:
            for r in selected:
                print(f"{year_from_resource(r)}\t{r['id']}\t{r['name']}\t{r['url']}")
            return 0

        summary_rows: list[dict[str, Any]] = []
        provenance: list[dict[str, Any]] = []
        current_2026 = pd.DataFrame()
        for resource in selected:
            year = year_from_resource(resource)
            data, method, api_status = get_focused_resource(session, resource)
            filename = resource.get("name") or f"{year}-Gasto-FEN.csv"
            output = args.output_dir / Path(filename).name
            data.to_csv(output, index=False, encoding="utf-8-sig")
            LOG.info("%s: %s filas (%s) -> %s", year, f"{len(data):,}", method, output)
            provenance.append({"year": year, "resource_id": resource["id"], "name": filename,
                               "source_url": resource.get("url"), "retrieval_method": method,
                               "datastore_status": api_status, "rows": len(data)})
            if year in {2015, 2016} and not data.empty:
                summary_rows.append(summarize_historic_fen(year, data, resource["id"]))
            if year == 2026:
                current_2026 = data
                current_2026_id = resource["id"]
        if 2017 in args.years:
            path = args.output_dir / "2017-Asignacion-FEN-MEF.csv"
            write_historical_2017(path)
            LOG.info("Resumen 2017 MEF -> %s", path)
            summary_rows.extend([
                {"anio": 2017, "medida": "Actividad 5005978: Atención frente a lluvias y peligros asociados",
                 "PIA_S/": 0, "PIM_S/": 1_470_000_000,
                 "asignacion_reportada_S/": None, "marco_autorizado_S/": None,
                 "monto_proyecto_S/": None,
                 "devengado_S/": 1_246_000_000,
                 "alcance": "Actividad focalizada a respuesta frente al Niño Costero/lluvias; millones redondeados",
                 "unidad": "soles; cifras del informe redondeadas a millones",
                 "fuente": MEF_2017_REPORT},
                {"anio": 2017, "medida": "PP 0068 completo (referencia amplia, no exclusiva FEN)",
                 "PIA_S/": 748_200_000, "PIM_S/": 4_360_500_000,
                 "asignacion_reportada_S/": None, "marco_autorizado_S/": None,
                 "monto_proyecto_S/": None,
                 "devengado_S/": 2_977_500_000,
                 "alcance": "Incluye reducción de riesgos, otras emergencias y reconstrucción; millones redondeados",
                 "unidad": "soles; cifras del informe redondeadas a millones",
                 "fuente": MEF_2017_REPORT},
            ])
        if 2026 in args.years:
            if not current_2026.empty:
                summary_rows.extend(summarize_2026_fen(current_2026, current_2026_id))
        if 2025 in args.years:
            resource_2025 = next((r for r in selected if year_from_resource(r) == 2025), None)
            if resource_2025 and next((p["rows"] for p in provenance if p["year"] == 2025), 0) == 0:
                summary_rows.append({
                    "anio": 2025, "medida": "Recurso temático Ejecución del Gasto de Emergencias - FEN",
                    "PIA_S/": None, "PIM_S/": None, "asignacion_reportada_S/": None,
                    "marco_autorizado_S/": None, "monto_proyecto_S/": None, "devengado_S/": None,
                    "alcance": "El recurso MEF consultado no publicó filas para 2025; no debe interpretarse como asignación cero",
                    "unidad": "sin monto publicado en este recurso",
                    "fuente": resource_2025.get("url"),
                })
        if 2027 in args.years:
            summary_rows.append({
                "anio": 2027, "medida": "Intervenciones presupuestarias para hacer frente al FEN",
                "PIA_S/": None, "PIM_S/": None, "asignacion_reportada_S/": None,
                "marco_autorizado_S/": None,
                "monto_proyecto_S/": 2_488_000_000,
                "devengado_S/": None,
                "alcance": "Monto del proyecto de presupuesto 2027 informado por MEF; no es ejecución 2027",
                "unidad": "soles; cifra publicada redondeada a millones",
                "fuente": MEF_2027_GUIDE,
            })
        if summary_rows:
            pd.DataFrame(summary_rows).to_csv(
                args.output_dir / "Asignacion-FEN-Comparativo-MEF.csv", index=False, encoding="utf-8-sig"
            )
        metadata = {
            "source": "Portal de Datos Abiertos del MEF y publicaciones oficiales MEF",
            "catalog_api": CATALOG_DETAIL_URL,
            "datastore_api": DATASTORE_SEARCH_URL,
            "requested_years": sorted(set(args.years)),
            "resources": provenance,
            "notes": [
                "El catálogo FEN incluye sólo recursos focalizados, no presupuestos públicos completos.",
                "Para 2015/2016 el datastore puede estar vacío; se usa el CSV FEN enlazado por el propio catálogo.",
                "El catálogo temático FEN publica recursos hasta 2026; no hay un CSV de ejecución 2027 todavía.",
                "Las cifras de 2017 y el monto 2027 proceden de documentos oficiales, con su alcance descrito en el comparativo.",
            ],
        }
        (args.output_dir / "Asignacion-FEN-MEF-metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception as exc:
        LOG.error("Extracción FEN interrumpida: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
