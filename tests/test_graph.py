import numpy as np

from ikiz.graph.build import haversine_km, komsuluk


def test_haversine_bilinen_mesafe():
    # Taksim (41.0369, 28.9850) – Kadıköy (40.9903, 29.0290) ≈ 6.3 km
    m = haversine_km(np.array([41.0369, 40.9903]), np.array([28.9850, 29.0290]))
    assert m[0, 0] == 0
    assert 6.0 < m[0, 1] < 6.6
    assert np.allclose(m, m.T)


def test_komsuluk_simetrik_ve_bagli():
    rng = np.random.default_rng(0)
    lat = 41 + rng.random(30) * 0.1
    lon = 29 + rng.random(30) * 0.1
    adj = komsuluk(haversine_km(lat, lon), k=4)
    assert adj.shape == (30, 30)
    assert np.allclose(adj, adj.T)
    assert np.all(np.diag(adj) == 1)
    assert ((adj > 0).sum(1) >= 5).all()  # kendisi + en az 4 komşu
    assert adj.max() <= 1 and adj.min() >= 0
