# 🏙️ İstanbul Trafik Dijital İkizi

İstanbul trafiğinin gerçek zamanlı sanal kopyası: şehrin **şu anki** durumunu gösterir,
**sonraki 1 saati** Graph Neural Network ile tahmin eder ve **"şu yol kapanırsa ne olur?"**
senaryolarını simüle eder.

> 🚧 Geliştirme aşamasında — 6 günlük sprint, bkz. [Yol haritası](#yol-haritası)

## Mimari

```
 VERİ KAYNAKLARI          LAKEHOUSE (DuckDB + Parquet)        YAPAY ZEKÂ                 SUNUM
┌──────────────┐     ┌──────────────────────────────┐     ┌─────────────────────┐   ┌──────────────┐
│ İBB saatlik  │ ──► │ bronze: aylık ham parquet    │     │ GNN hız tahmini     │   │ 3D harita    │
│ trafik (CKAN)│     │ silver: seçili düğümler      │ ──► │ Senaryo motoru      │──►│ Senaryo paneli│
│ İBB canlı    │ ──► │ gold:   (T,N) tensör + graf  │     │ LLM ajanı           │   │ FastAPI      │
│ indeks (5dk) │     └──────────────────────────────┘     └─────────────────────┘   └──────────────┘
└──────────────┘
          ALTYAPI: Docker · Terraform · GCP (Cloud Run, GCS) · GitHub Actions
```

## Veri

| Kaynak | Çözünürlük | Kullanım |
|---|---|---|
| [İBB Saatlik Trafik Yoğunluk](https://data.ibb.gov.tr/dataset/hourly-traffic-density-data-set) | Geohash-6 (~1.2×0.6 km), 1 saat | Model eğitimi |
| [İBB Trafik İndeks Servisi](https://data.ibb.gov.tr/dataset/trafik-indeks-degeri-web-servisi) | Şehir geneli, 5 dk | Canlı durum |

**Mevcut gold set:** 400 düğüm × 4.416 saat (Ağu 2024 – Oca 2025), %94,7 gerçek ölçüm,
ortalama 9,4 komşu/düğüm. 141 MB CSV/ay → 9 MB Parquet/ay.

Veri doğrulaması: hafta içi 08:00 ortalama hız 51,9 km/s, hafta sonu 68,6 km/s;
en yoğun saat hafta içi 18:00 (46,5 km/s).

## Kurulum

```bash
pip install -r requirements.txt
python -m ikiz.ingest.download --son 6     # İBB verisini indir → bronze
python -m ikiz.graph.build --dugum 400     # silver + gold + graf
python -m ikiz.ingest.canli --surekli      # canlı indeks toplayıcı
pytest
```

## Sonuçlar

| Model | 1 saat MAE (km/s) |
|---|---|
| Naive (son değer) | 4.70 |
| *Tarihsel ortalama* | *gün 2* |
| *LightGBM* | *gün 2* |
| *GNN* | *gün 2* |

## Yol haritası

- [x] **Gün 1** — Veri hattı, lakehouse katmanları, graf, canlı toplayıcı
- [ ] **Gün 2** — Baseline'lar + GNN eğitimi
- [ ] **Gün 3** — FastAPI, senaryo motoru, LLM ajanı
- [ ] **Gün 4** — 3D harita arayüzü
- [ ] **Gün 5** — Docker, Terraform, GCP, CI/CD
- [ ] **Gün 6** — İzleme, testler, demo
