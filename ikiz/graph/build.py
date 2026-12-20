"""Bronze → Silver → Gold: düğüm seçimi, saatlik hız matrisi ve komşuluk grafı.

Kullanım:
    python -m ikiz.graph.build --dugum 400

Çıktılar (data/lake/gold):
    hiz.npy      (T, N) float32   saatlik ortalama hız (km/s), boşluklar doldurulmuş
    arac.npy     (T, N) float32   saatlik araç sayısı
    maske.npy    (T, N) bool      True = gerçek ölçüm, False = doldurulmuş
    zaman.parquet               T satır, saat damgaları
    dugumler.parquet            N satır: geohash, lat, lon, istatistikler
    adj.npy      (N, N) float32   ağırlıklı komşuluk matrisi
"""
import argparse
import json

import duckdb
import numpy as np
import pandas as pd

from ikiz import config


def haversine_km(lat, lon):
    """Tüm düğüm çiftleri arası mesafe matrisi (km)."""
    lat, lon = np.radians(lat), np.radians(lon)
    dlat = lat[:, None] - lat[None, :]
    dlon = lon[:, None] - lon[None, :]
    a = np.sin(dlat / 2) ** 2 + np.cos(lat[:, None]) * np.cos(lat[None, :]) * np.sin(dlon / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def komsuluk(mesafe: np.ndarray, k: int = 8, esik: float = 0.1) -> np.ndarray:
    """DCRNN tarzı Gauss çekirdekli komşuluk; her düğüm en yakın k komşusuna bağlanır.

    k-NN bağlantıları ağırlık ne kadar küçük olursa olsun korunur (en az `esik`),
    böylece şehrin seyrek kenarlarındaki düğümler grafta yalnız kalmaz.
    """
    sigma = mesafe[mesafe > 0].std()
    w = np.exp(-((mesafe / sigma) ** 2))
    knn = np.argsort(mesafe, axis=1)[:, 1 : k + 1]
    m = np.zeros_like(w, dtype=bool)
    np.put_along_axis(m, knn, True, axis=1)
    m = m | m.T                       # simetrik
    w = np.where(m, np.maximum(w, esik), 0.0)
    np.fill_diagonal(w, 1.0)
    return w.astype(np.float32)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dugum", type=int, default=400, help="Seçilecek düğüm sayısı")
    ap.add_argument("--kapsama", type=float, default=0.90, help="Asgari saat kapsaması")
    a = ap.parse_args()

    con = duckdb.connect(str(config.DB))
    con.execute(f"""
        CREATE OR REPLACE VIEW bronze AS
        SELECT * FROM read_parquet('{config.BRONZE.as_posix()}/*.parquet')
        WHERE ts IS NOT NULL
          AND lat BETWEEN {config.ENLEM[0]} AND {config.ENLEM[1]}
          AND lon BETWEEN {config.BOYLAM[0]} AND {config.BOYLAM[1]}
          AND ort_hiz BETWEEN 1 AND 200
    """).fetchall()
    toplam_saat = con.execute("SELECT count(DISTINCT ts) FROM bronze").fetchall()[0][0]
    print(f"Bronze: {toplam_saat:,} farklı saat")

    # --- Silver: güvenilir ve yoğun düğümleri seç ---
    dugum = con.execute(f"""
        SELECT geohash, avg(lat) lat, avg(lon) lon,
               count(DISTINCT ts) / {toplam_saat}::DOUBLE AS kapsama,
               avg(arac) ort_arac, avg(ort_hiz) ort_hiz
        FROM bronze GROUP BY geohash
        HAVING kapsama >= {a.kapsama}
        ORDER BY ort_arac DESC
        LIMIT {a.dugum}
    """).df()
    print(f"Seçilen düğüm: {len(dugum)} (kapsama ≥ {a.kapsama:.0%})")
    con.register("secili", dugum[["geohash"]])
    con.execute(f"""
        COPY (SELECT b.ts, b.geohash, b.ort_hiz, b.min_hiz, b.max_hiz, b.arac
              FROM bronze b JOIN secili USING (geohash))
        TO '{(config.SILVER / "trafik_secili.parquet").as_posix()}' (FORMAT parquet, COMPRESSION zstd)
    """).fetchall()
    uzun = con.execute("""
        SELECT date_trunc('hour', ts) ts, geohash, avg(ort_hiz) hiz, sum(arac) arac
        FROM bronze JOIN secili USING (geohash) GROUP BY 1, 2
    """).df()
    con.close()

    # --- Gold: (T, N) matrisleri ---
    sira = dugum["geohash"].tolist()
    zaman = pd.date_range(uzun.ts.min(), uzun.ts.max(), freq="h")
    hiz = uzun.pivot(index="ts", columns="geohash", values="hiz").reindex(index=zaman, columns=sira)
    arac = uzun.pivot(index="ts", columns="geohash", values="arac").reindex(index=zaman, columns=sira)
    maske = hiz.notna().to_numpy()

    # Kısa boşluklar: doğrusal; uzun boşluklar: düğümün hafta-saati medyanı
    hiz = hiz.interpolate(limit=3, limit_area="inside")
    hafta_saat = zaman.dayofweek * 24 + zaman.hour
    profil = hiz.groupby(hafta_saat).transform("median")
    hiz = hiz.fillna(profil).fillna(hiz.mean())
    arac = arac.fillna(arac.groupby(hafta_saat).transform("median")).fillna(0)

    mesafe = haversine_km(dugum.lat.to_numpy(), dugum.lon.to_numpy())
    adj = komsuluk(mesafe)

    g = config.GOLD
    np.save(g / "hiz.npy", hiz.to_numpy(np.float32))
    np.save(g / "arac.npy", arac.to_numpy(np.float32))
    np.save(g / "maske.npy", maske)
    np.save(g / "adj.npy", adj)
    np.save(g / "mesafe.npy", mesafe.astype(np.float32))
    pd.DataFrame({"ts": zaman}).to_parquet(g / "zaman.parquet")
    dugum.to_parquet(g / "dugumler.parquet")

    ozet = {
        "saat": len(zaman), "dugum": len(sira),
        "baslangic": str(zaman[0]), "bitis": str(zaman[-1]),
        "gercek_olcum_orani": round(float(maske.mean()), 4),
        "ortalama_komsu": round(float((adj > 0).sum(1).mean() - 1), 2),
        "ortalama_hiz": round(float(hiz.to_numpy().mean()), 2),
    }
    (g / "ozet.json").write_text(json.dumps(ozet, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(ozet, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
