"""Sunucusuz sürüm: dijital ikizi GitHub Pages'te, tamamen tarayıcıda çalışacak şekilde paketler.

Kullanım:
    python -m ikiz.statik            # → site/

site/
    index.html        web/index.html + statik mod
    statik.js         tarayıcıdaki ikiz motoru (onnxruntime-web)
    app.js, stil.css  arayüzün kodu ve stili (web/ ile aynı)
    model.onnx        STGNN (0,9 MB)
    veri/meta.json    boyutlar, normalizasyon, zaman ekseni, doğrulama örneği
    veri/dugumler.json
    veri/hiz.bin      (T', N) float32 — test penceresi
    veri/profil.bin   (T', N) float32
    veri/maske.bin    (T', N) uint8
    veri/performans.json  test hataları: ufka göre (data/sonuclar.json) ve günün saatine göre

Model girdileri tarayıcıda hız + profil + zamandan yeniden üretilir (ozellik_dizisi ile aynı formül);
meta.json'daki "dogrulama" örneği, JS çıktısının Python ile aynı olduğunu sayfa açılırken kontrol eder.
"""
import json
import shutil

import numpy as np

from ikiz import config
from ikiz.model.senaryo import MODEL_DIZIN, IkizMotoru
from ikiz.model.veri import GIRDI, UFUK, pencere

SITE = config.KOK / "site"
DOGRULAMA_TS = "2025-01-15T08:00"
DOGRULAMA_KAPALI = (41.045, 29.034, 4)   # 15 Temmuz Şehitler Köprüsü, 4 hücre


def performans(m: IkizMotoru, test_bas: int) -> dict:
    """Model sayfası için: modellerin ufka göre MAE'si ve 1 saat sonrası için saatlik MAE."""
    v = m.v
    hata = {k: np.zeros((24, 2)) for k in ("stgnn", "profil", "naive")}
    for t in range(max(test_bas, GIRDI), len(v.zaman) - UFUK):
        ms = v.maske[t].astype(bool)
        if not ms.any():
            continue
        g, s = v.hiz[t], v.zaman[t].hour
        for k, p in (("stgnn", m.tahmin(t)[0]), ("profil", v.profil[t]), ("naive", v.hiz[t - 1])):
            hata[k][s] += (np.abs(p - g)[ms].sum(), ms.sum())
    sonuc = json.loads((config.VERI / "sonuclar.json").read_text(encoding="utf-8"))
    return {
        "saatlik_mae_1sa": {k: [round(a / n, 3) if n else None for a, n in h] for k, h in hata.items()},
        "ufuk_mae": {ad: [r["metrik"][f"{q}s"]["MAE"] for q in range(1, UFUK + 1)] for ad, r in sonuc.items()},
    }


def main() -> None:
    m = IkizMotoru()
    v = m.v
    test_bas, _ = v.bolum["test"]
    bas = test_bas - GIRDI                    # ilk test örneği için 12 saatlik geçmiş
    son = len(v.zaman)
    (SITE / "veri").mkdir(parents=True, exist_ok=True)

    v.hiz[bas:son].astype("<f4").tofile(SITE / "veri" / "hiz.bin")
    v.profil[bas:son].astype("<f4").tofile(SITE / "veri" / "profil.bin")
    v.maske[bas:son].astype(np.uint8).tofile(SITE / "veri" / "maske.bin")

    d = v.dugumler
    dugumler = [{"id": i, "geohash": r.geohash, "lat": round(r.lat, 5), "lon": round(r.lon, 5),
                 "ort_hiz": round(r.ort_hiz, 1), "ort_arac": round(r.ort_arac, 1)}
                for i, r in enumerate(d.itertuples())]
    (SITE / "veri" / "dugumler.json").write_text(json.dumps(dugumler), encoding="utf-8")

    # Tarayıcının kendini doğrulaması için Python'da hesaplanmış referans sonuçlar
    t = int(v.zaman.get_indexer([np.datetime64(DOGRULAMA_TS)])[0])
    x, prof = pencere(v, m.oz, np.array([t]))
    tahmin = m._tahmin(x, prof)[0]
    kapali = m.en_yakin_dugumler(*DOGRULAMA_KAPALI[:2], DOGRULAMA_KAPALI[2])
    sen = m.senaryo(t, kapali)

    meta = {
        "N": int(v.N), "T": int(son - bas), "girdi": GIRDI, "ufuk": UFUK,
        "ort": float(v.ort), "std": float(v.std),
        "zaman0": v.zaman[bas].strftime("%Y-%m-%dT%H:%M"),       # yerel saat, saat dilimsiz
        "test_baslangic": v.zaman[test_bas].strftime("%Y-%m-%dT%H:%M"),
        "bitis": v.zaman[son - UFUK].strftime("%Y-%m-%dT%H:%M"),
        "dogrulama": {
            "ts": DOGRULAMA_TS, "tahmin_ilk8": np.round(tahmin[:, :8], 4).tolist(),
            "kapali_nokta": DOGRULAMA_KAPALI, "kapali": kapali,
            "senaryo_fark_min": round(float(sen.fark.min()), 4),
            "etkilenen": int(len(sen.etkilenen())),
        },
        "kaynak": "İBB Açık Veri Portalı — Saatlik Trafik Yoğunluk Veri Seti",
    }
    (SITE / "veri" / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    (SITE / "veri" / "performans.json").write_text(
        json.dumps(performans(m, test_bas), ensure_ascii=False), encoding="utf-8")

    shutil.copy(MODEL_DIZIN / "stgnn.onnx", SITE / "model.onnx")
    for ad in ("statik.js", "app.js", "stil.css"):
        shutil.copy(config.KOK / "web" / ad, SITE / ad)
    html = (config.KOK / "web" / "index.html").read_text(encoding="utf-8")
    enjekte = ('<script>window.IKIZ_STATIK = true;</script>\n'
               '<script src="https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/ort.min.js"></script>\n'
               '<script src="statik.js"></script>\n</head>')
    (SITE / "index.html").write_text(html.replace("</head>", enjekte, 1), encoding="utf-8")
    (SITE / ".nojekyll").write_text("")

    boyut = sum(f.stat().st_size for f in SITE.rglob("*") if f.is_file()) / 1e6
    print(f"✓ site/ hazır: {meta['T']} saat × {meta['N']} hücre, toplam {boyut:.1f} MB")
    print(f"  doğrulama: {DOGRULAMA_TS}, kapalı={kapali}, etkilenen={meta['dogrulama']['etkilenen']}")


if __name__ == "__main__":
    main()
