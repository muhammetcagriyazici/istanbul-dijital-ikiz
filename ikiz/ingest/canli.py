"""İBB canlı trafik indeksini (5 dk çözünürlük) toplar.

Kullanım:
    python -m ikiz.ingest.canli            # tek sefer çek ve yaz
    python -m ikiz.ingest.canli --surekli  # 5 dakikada bir, durdurulana kadar

Veri data/canli.duckdb içindeki `trafik_indeks` tablosuna upsert edilir;
API son birkaç saati döndürdüğü için kesintiler kendiliğinden kapanır.
"""
import argparse
import time
from datetime import datetime

import duckdb
import pandas as pd
import requests

from ikiz import config

CANLI_DB = config.VERI / "canli.duckdb"


def cek() -> pd.DataFrame:
    r = requests.get(config.CANLI_INDEKS, timeout=30)
    r.raise_for_status()
    df = pd.DataFrame(r.json()).rename(columns={"TrafficIndex": "indeks", "TrafficIndexDate": "ts"})
    df["ts"] = pd.to_datetime(df["ts"])
    return df[["ts", "indeks"]]


def yaz(df: pd.DataFrame) -> int:
    con = duckdb.connect(str(CANLI_DB))
    con.execute("CREATE TABLE IF NOT EXISTS trafik_indeks (ts TIMESTAMP PRIMARY KEY, indeks INTEGER)").fetchall()
    once = con.execute("SELECT count(*) FROM trafik_indeks").fetchall()[0][0]
    con.register("yeni", df)
    con.execute("INSERT OR REPLACE INTO trafik_indeks SELECT ts, indeks FROM yeni").fetchall()
    sonra = con.execute("SELECT count(*) FROM trafik_indeks").fetchall()[0][0]
    con.close()
    return sonra - once


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--surekli", action="store_true")
    ap.add_argument("--aralik", type=int, default=300, help="saniye")
    a = ap.parse_args()
    while True:
        try:
            df = cek()
            n = yaz(df)
            son = df.sort_values("ts").iloc[-1]
            print(f"[{datetime.now():%H:%M:%S}] +{n} kayıt | son: {son.ts:%H:%M} indeks={son.indeks}")
        except Exception as e:  # servis sürekli çalışmalı; hatayı logla, devam et
            print(f"[{datetime.now():%H:%M:%S}] HATA: {e}")
        if not a.surekli:
            break
        time.sleep(a.aralik)


if __name__ == "__main__":
    main()
