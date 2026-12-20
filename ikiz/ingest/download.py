"""İBB saatlik trafik yoğunluğu verisini indirir ve bronze katmanına Parquet olarak yazar.

Kullanım:
    python -m ikiz.ingest.download --son 4          # en yeni 4 ay
    python -m ikiz.ingest.download --aylar 202410 202411

Her ay idempotenttir: parquet zaten varsa atlanır. Ham CSV temp klasöre iner,
dönüştürüldükten sonra silinir.
"""
import argparse
import re
import time

import duckdb
import requests
from tqdm import tqdm

from ikiz import config

AY_RE = re.compile(r"traffic_density_(\d{6})\.csv")


def kaynaklari_listele() -> dict[str, str]:
    """{'202410': url, ...} döndürür."""
    r = requests.get(config.CKAN, params={"id": config.TRAFIK_PAKET}, timeout=60)
    r.raise_for_status()
    aylar = {}
    for res in r.json()["result"]["resources"]:
        m = AY_RE.search(res.get("url", ""))
        if m:
            aylar[m.group(1)] = res["url"]
    return dict(sorted(aylar.items()))


def indir(url: str, hedef, deneme: int = 4) -> None:
    for i in range(deneme):
        try:
            with requests.get(url, stream=True, timeout=120) as r:
                r.raise_for_status()
                toplam = int(r.headers.get("content-length", 0))
                gecici = hedef.with_suffix(".part")
                with open(gecici, "wb") as f, tqdm(
                    total=toplam, unit="B", unit_scale=True, desc=hedef.name, leave=False
                ) as bar:
                    for parca in r.iter_content(1 << 20):
                        f.write(parca)
                        bar.update(len(parca))
                gecici.replace(hedef)
                return
        except requests.RequestException as e:
            bekle = 2 ** i * 5
            print(f"  ! {e} — {bekle}s sonra tekrar")
            time.sleep(bekle)
    raise RuntimeError(f"İndirilemedi: {url}")


def csv_to_parquet(csv, parquet) -> int:
    """Tipleri düzeltip zstd sıkıştırmalı parquet yazar. Satır sayısını döndürür."""
    con = duckdb.connect()
    con.execute(f"""
        COPY (
            SELECT
                TRY_CAST(DATE_TIME AS TIMESTAMP)        AS ts,
                TRY_CAST(LATITUDE  AS DOUBLE)           AS lat,
                TRY_CAST(LONGITUDE AS DOUBLE)           AS lon,
                GEOHASH                                 AS geohash,
                TRY_CAST(MINIMUM_SPEED AS SMALLINT)     AS min_hiz,
                TRY_CAST(MAXIMUM_SPEED AS SMALLINT)     AS max_hiz,
                TRY_CAST(AVERAGE_SPEED AS SMALLINT)     AS ort_hiz,
                TRY_CAST(NUMBER_OF_VEHICLES AS INTEGER) AS arac
            FROM read_csv('{csv.as_posix()}', header=true, all_varchar=true)
        ) TO '{parquet.as_posix()}' (FORMAT parquet, COMPRESSION zstd)
    """).fetchall()
    n = con.execute(f"SELECT count(*) FROM '{parquet.as_posix()}'").fetchall()[0][0]
    con.close()
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--aylar", nargs="+", help="YYYYMM listesi")
    g.add_argument("--son", type=int, help="En yeni N ay")
    ap.add_argument("--csv-sakla", action="store_true", help="Ham CSV'yi silme")
    a = ap.parse_args()

    kaynak = kaynaklari_listele()
    print(f"Portalda {len(kaynak)} ay var: {min(kaynak)} → {max(kaynak)}")
    secilen = a.aylar if a.aylar else list(kaynak)[-a.son:]

    for ay in secilen:
        if ay not in kaynak:
            print(f"✗ {ay} portalda yok, atlanıyor")
            continue
        pq = config.BRONZE / f"ay={ay}.parquet"
        if pq.exists():
            print(f"✓ {ay} zaten var")
            continue
        csv = config.HAM_CSV / f"traffic_density_{ay}.csv"
        if not csv.exists():
            indir(kaynak[ay], csv)
        n = csv_to_parquet(csv, pq)
        mb_csv, mb_pq = csv.stat().st_size / 1e6, pq.stat().st_size / 1e6
        print(f"✓ {ay}: {n:,} satır  {mb_csv:.0f} MB CSV → {mb_pq:.0f} MB parquet")
        if not a.csv_sakla:
            csv.unlink()


if __name__ == "__main__":
    main()
