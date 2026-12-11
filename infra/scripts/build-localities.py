#!/usr/bin/env python3
"""Builds the Spanish municipalities catalog (CSV) from GeoNames `ES.zip` (stdlib only).

Source: https://download.geonames.org/export/dump/ES.zip (CC BY 4.0, https://www.geonames.org).
Keeps the features with code ADM3 whose `admin3` is a 5-digit INE municipality code, and writes a
deterministic CSV (sorted by code) to
`apps/api/src/cupid_api/modules/profiles/infrastructure/data/localities_es.csv`.

    python3 infra/scripts/build-localities.py [--zip ES.zip] [--out PATH]

Without `--zip` the file is downloaded. The province is derived from the first two digits of the
INE code (official names below). Coordinates are the municipality centre (approximate).
"""

import argparse
import csv
import io
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = "https://download.geonames.org/export/dump/ES.zip"
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "apps/api/src/cupid_api/modules/profiles/infrastructure/data/localities_es.csv"

PROVINCES = {
    "01": "Araba/Álava",
    "02": "Albacete",
    "03": "Alicante/Alacant",
    "04": "Almería",
    "05": "Ávila",
    "06": "Badajoz",
    "07": "Illes Balears",
    "08": "Barcelona",
    "09": "Burgos",
    "10": "Cáceres",
    "11": "Cádiz",
    "12": "Castellón/Castelló",
    "13": "Ciudad Real",
    "14": "Córdoba",
    "15": "A Coruña",
    "16": "Cuenca",
    "17": "Girona",
    "18": "Granada",
    "19": "Guadalajara",
    "20": "Gipuzkoa",
    "21": "Huelva",
    "22": "Huesca",
    "23": "Jaén",
    "24": "León",
    "25": "Lleida",
    "26": "La Rioja",
    "27": "Lugo",
    "28": "Madrid",
    "29": "Málaga",
    "30": "Murcia",
    "31": "Navarra",
    "32": "Ourense",
    "33": "Asturias",
    "34": "Palencia",
    "35": "Las Palmas",
    "36": "Pontevedra",
    "37": "Salamanca",
    "38": "Santa Cruz de Tenerife",
    "39": "Cantabria",
    "40": "Segovia",
    "41": "Sevilla",
    "42": "Soria",
    "43": "Tarragona",
    "44": "Teruel",
    "45": "Toledo",
    "46": "Valencia/València",
    "47": "Valladolid",
    "48": "Bizkaia",
    "49": "Zamora",
    "50": "Zaragoza",
    "51": "Ceuta",
    "52": "Melilla",
}
assert len(PROVINCES) == 52

# GeoNames sometimes lists an English exonym or a misspelt name for a big city.
NAME_OVERRIDES = {"41091": "Sevilla", "14021": "Córdoba"}
TRAILING_ARTICLE = re.compile(r"(.+), (la|el|los|las|a|o|as|os|les|els|l')", re.IGNORECASE)

HEADER = ["id", "name", "province", "province_code", "population", "latitude", "longitude"]
INE = re.compile(r"[0-9]{5}")


def clean_name(code: str, raw: str) -> str:
    """`Ballestero, El` -> `El Ballestero`; `Coruña, A` -> `A Coruña`; fixes a few exonyms."""
    name = NAME_OVERRIDES.get(code, raw.strip())
    match = TRAILING_ARTICLE.fullmatch(name)
    if match:
        article = match.group(2)
        article = article[0].upper() + article[1:]
        name = (
            f"{article}{match.group(1)}" if article.endswith("'") else f"{article} {match.group(1)}"
        )
    return name


def read_rows(zip_bytes: bytes) -> list[list[str]]:
    rows: dict[str, list[str]] = {}
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
        with archive.open("ES.txt") as raw:
            for line in io.TextIOWrapper(raw, encoding="utf-8"):
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 15 or cols[7] != "ADM3" or not INE.fullmatch(cols[12]):
                    continue
                code = cols[12]
                province_code = code[:2]
                if province_code not in PROVINCES:
                    continue
                name = clean_name(code, cols[1])
                population = int(cols[14] or 0)
                lat, lon = float(cols[4]), float(cols[5])
                row = [
                    code,
                    name,
                    PROVINCES[province_code],
                    province_code,
                    str(population),
                    f"{lat:.5f}",
                    f"{lon:.5f}",
                ]
                previous = rows.get(code)
                if previous is None or population > int(previous[4]):
                    rows[code] = row
    return [rows[code] for code in sorted(rows)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--zip", type=Path, help="local ES.zip (downloaded when omitted)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    if args.zip is not None:
        data = args.zip.read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=60) as response:  # noqa: S310 (fixed https URL)
            data = response.read()
    rows = read_rows(data)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows(rows)
    print(f"{len(rows)} municipalities -> {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
