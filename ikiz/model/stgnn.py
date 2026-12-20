"""Uzay-zamansal Graph Neural Network (Graph WaveNet esinli), saf PyTorch.

Girdi  x: (B, F, N, P)   — F özellik, N düğüm, P geçmiş saat
Çıktı  y: (B, Q, N)      — profilden sapma (normalize), Q ufuk

Bileşenler:
- Kapılı genişletilmiş zamansal evrişim (tanh ⊙ sigmoid)
- Difüzyon graf evrişimi: sabit geçiş matrisi P = D⁻¹A ve öğrenilen uyarlanabilir
  komşuluk softmax(ReLU(E₁E₂ᵀ)) — model, haritada yan yana olmayan ama birlikte
  sıkışan bölgeleri kendisi bulur.
- Her bloktan skip bağlantıları → çıktı başlığı
"""
import torch
import torch.nn as nn
import torch.nn.functional as F


class GrafKonv(nn.Module):
    def __init__(self, c_in: int, c_out: int, n_destek: int, adim: int = 1, dropout: float = 0.2):
        super().__init__()
        self.adim = adim
        self.lin = nn.Conv2d(c_in * (1 + n_destek * adim), c_out, 1)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor, destekler: list[torch.Tensor]) -> torch.Tensor:
        cikti = [x]
        for A in destekler:
            h = x
            for _ in range(self.adim):
                h = torch.einsum("bcnt,mn->bcmt", h, A)  # komşulardan bilgi topla
                cikti.append(h)
        return self.dropout(self.lin(torch.cat(cikti, dim=1)))


class Blok(nn.Module):
    def __init__(self, c: int, skip: int, genislik: int, n_destek: int):
        super().__init__()
        self.filtre = nn.Conv2d(c, c, (1, 2), dilation=(1, genislik))
        self.kapi = nn.Conv2d(c, c, (1, 2), dilation=(1, genislik))
        self.graf = GrafKonv(c, c, n_destek)
        self.skip = nn.Conv2d(c, skip, 1)
        self.norm = nn.BatchNorm2d(c)

    def forward(self, x, destekler):
        h = torch.tanh(self.filtre(x)) * torch.sigmoid(self.kapi(x))
        s = self.skip(h[..., -1:])
        h = self.graf(h, destekler) + x[..., -h.size(-1):]   # artık bağlantı
        return self.norm(h), s


class STGNN(nn.Module):
    def __init__(self, adj: torch.Tensor, f_in: int, ufuk: int, c: int = 32, skip: int = 64,
                 gomme: int = 10, genislikler=(1, 2, 4, 1, 2)):
        super().__init__()
        N = adj.shape[0]
        self.register_buffer("P", adj / adj.sum(1, keepdim=True))   # satır-normalize geçiş
        self.E1 = nn.Parameter(torch.randn(N, gomme) * 0.1)
        self.E2 = nn.Parameter(torch.randn(N, gomme) * 0.1)
        self.giris = nn.Conv2d(f_in, c, 1)
        self.bloklar = nn.ModuleList(Blok(c, skip, d, n_destek=2) for d in genislikler)
        self.cikis = nn.Sequential(nn.ReLU(), nn.Conv2d(skip, 128, 1), nn.ReLU(), nn.Conv2d(128, ufuk, 1))
        self.alici = 1 + sum(genislikler)   # alıcı alan (saat)

    def uyarlanabilir(self) -> torch.Tensor:
        return F.softmax(F.relu(self.E1 @ self.E2.T), dim=1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        if x.size(-1) < self.alici:
            x = F.pad(x, (self.alici - x.size(-1), 0))
        destekler = [self.P, self.uyarlanabilir()]
        h = self.giris(x)
        skip = 0
        for b in self.bloklar:
            h, s = b(h, destekler)
            skip = skip + s
        return self.cikis(skip).squeeze(-1)   # (B, Q, N)
