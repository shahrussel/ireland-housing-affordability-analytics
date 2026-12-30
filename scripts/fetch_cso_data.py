#!/usr/bin/env python3
"""Reproducible downloader for the 5 official CSO.ie PxStat datasets."""
import hashlib
import urllib.request
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

TABLES = [
    ("HPM09", "CSV/1.0/en", "HPM09.csv"),
    ("MUM01", "CSV/1.0/en", "MUM01.csv"),
    ("EHQ03", "CSV/1.0/en", "EHQ03.csv"),
    ("QLF18", "CSV/1.0/en", "QLF18.csv"),
    ("RIA02", "CSV/1.0/en", "RIA02.csv"),
]

BASE = "https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset"


def main():
    for code, fmt, fname in TABLES:
        url = f"{BASE}/{code}/{fmt}"
        out = RAW / fname
        req = urllib.request.Request(url, headers={"User-Agent": "ireland-cso-portfolio/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        out.write_bytes(data)
        sha = hashlib.sha256(data).hexdigest()
        print(f"Downloaded {fname}: {len(data)/(1024*1024):.2f} MB | SHA-256={sha}")


if __name__ == "__main__":
    main()
