"""
Çakıroğlu XML Servisi

XML yapısı:
    <Urunler>
      <Urun>
        <StokKodu>BRD-511248</StokKodu>
        <Marka>BRIDGESTONE</Marka>
        <Miktar>19</Miktar>
        <Aciklama/>
        <UrunAdi>255/40R18 99Y XL TURANZA T005 EXT MOE</UrunAdi>
        <Fiyat>11750.00</Fiyat>
        <Dot>2025</Dot>
        <Mevsim>Yaz</Mevsim>
      </Urun>
      ...
    </Urunler>

Ebat bilgisi UrunAdi alanının başında yer alır (ör. "255/40R18 99Y XL ...").
Django DB cache kullanılır.
"""

import re
import requests
import xml.etree.ElementTree as ET
from dataclasses import dataclass


from .mevsim import mevsim_bul
from .tedarikci_ayarlari import tedarikci_ayari
from .ebat import ebat_eslesir, standart_ebat
from .degerler import atla, fiyat_oku, stok_oku
from .katalog_onbellek import ToptanciAramaHatasi, katalog_kaydet, katalog_onbellek

CACHE_KEY       = "cakiroglu_tum_urunler_m1"
CACHE_KEY_STALE = f"{CACHE_KEY}_stale"
CACHE_TTL       = 55 * 60        # 55 dakika
CACHE_TTL_STALE = 24 * 60 * 60   # 24 saat fallback


@dataclass
class LastikUrun:
    toptanci:  str
    stok_kodu: str
    marka:     str
    urun_adi:  str
    fiyat:     float
    miktar:    int
    dot:       str
    mevsim:    str

    @property
    def fiyat_str(self) -> str:
        return f"{self.fiyat:,.2f} ₺"

    @property
    def stok_str(self) -> str:
        if self.miktar <= 0:
            return "Yok"
        if self.miktar <= 4:
            return f"Son {self.miktar} adet"
        return f"{self.miktar} adet"


@katalog_onbellek(CACHE_KEY, CACHE_KEY_STALE)
def cakiroglu_verileri_getir() -> list[LastikUrun]:
    """
    Çakıroğlu XML'ini çekip tüm ürün listesini döner.
    Django DB cache'e yazar — tüm worker'lar aynı cache'i paylaşır.
    """
    try:
        resp = requests.get(tedarikci_ayari("CAKIROGLU_XML_URL"), timeout=20)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
    except requests.RequestException as e:
        raise ToptanciAramaHatasi("Bağlantı hatası") from e
    except ET.ParseError as e:
        raise ToptanciAramaHatasi("XML parse hatası") from e

    urunler = []
    for urun in root.findall("Urun"):
        try:
            miktar_raw = (urun.findtext("Miktar", "0") or "0").strip()
            # "8+" veya "8 +" gibi değerleri de handle et
            miktar = stok_oku(miktar_raw.rstrip("+").strip() or "0")
            if miktar <= 0:
                atla("stoksuz")
                continue

            fiyat = fiyat_oku(urun.findtext("Fiyat", "0") or "0")
            if fiyat < 100:
                atla("fiyat")
                continue

            mevsim_raw = (urun.findtext("Mevsim", "") or "").strip()
            dot_raw    = (urun.findtext("Dot", "") or "").strip()

            # Dot: "2025" gibi geliyor, 4 haneli yıl değilse boş bırak
            dot = dot_raw if re.fullmatch(r"20\d{2}", dot_raw) else ""

            urun_adi   = (urun.findtext("UrunAdi", "") or "").strip()

            urunler.append(LastikUrun(
                toptanci  = "Çakıroğlu",
                stok_kodu = (urun.findtext("StokKodu", "") or "").strip(),
                marka     = (urun.findtext("Marka", "") or "").strip(),
                urun_adi  = urun_adi,
                fiyat     = fiyat,
                miktar    = miktar,
                dot       = dot,
                mevsim    = mevsim_bul(mevsim_raw, urun_adi),
            ))
        except (ValueError, TypeError):
            continue

    katalog_kaydet(urunler, CACHE_KEY, CACHE_TTL, CACHE_KEY_STALE, CACHE_TTL_STALE)
    print(f"[Çakıroğlu] {len(urunler)} ürün DB cache'e yazıldı ({CACHE_TTL // 60} dk)")
    return urunler


def cakiroglu_ara(ebat: str, marka: str = "", mevsim: str = "") -> list[LastikUrun]:
    """
    Çakıroğlu verilerini filtreler.

    ebat:   "205/55R16"  → UrunAdi içinde arar
    marka:  "Bridgestone" → Marka alanında arar
    mevsim: "Yaz" / "Kış" / "4 Mevsim" → boşsa hepsi gelir
    """
    tum_urunler = cakiroglu_verileri_getir()

    ebat_temiz = standart_ebat(ebat)
    marka_temiz  = marka.strip().upper()
    mevsim_temiz = mevsim.strip()

    sonuclar = []
    for u in tum_urunler:

        # Ebat eşleşmesi — UrunAdi içinde geçiyor mu?
        if ebat_temiz and not ebat_eslesir(ebat_temiz, u.urun_adi):
            continue

        # Marka filtresi
        if marka_temiz and (marka_temiz not in u.marka.upper() and marka_temiz not in u.urun_adi.upper()):
            continue

        # Mevsim filtresi
        if mevsim_temiz and mevsim_temiz.lower() not in u.mevsim.lower():
            continue

        sonuclar.append(u)

    sonuclar.sort(key=lambda x: x.fiyat)
    return sonuclar
