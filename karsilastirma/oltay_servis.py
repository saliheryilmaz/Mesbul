"""
Oltay Lastik XML Servisi

XML yapısı:
    <Stoklar>
      <Stok>
        <Urun_Kodu>BF008206</Urun_Kodu>
        <Urun_Adi>265/70R16 117/114S ALL-TERRAIN BF GOODRICH</Urun_Adi>
        <Marka>BFGOODRICH</Marka>
        <Fiyat>15000,000000</Fiyat>      ← virgüllü ondalık
        <Adet>0,00</Adet>               ← virgüllü, stok
        <DOT>2025</DOT>
        <Aktiflik_Durumu>1</Aktiflik_Durumu>  ← 0 = pasif, atla
      </Stok>
      ...
    </Stoklar>

NOT: Adet = 0 veya Aktiflik_Durumu = 0 olanlar atlanır.
     Mevsim Urun_Adi'ndan çıkarılır.
     Django DB cache kullanılır.
"""

import re
import requests
import xml.etree.ElementTree as ET
from dataclasses import dataclass, replace

from django.core.cache import cache

from .mevsim import mevsim_bul
from .tedarikci_ayarlari import tedarikci_ayari
from .katalog_onbellek import ToptanciAramaHatasi, katalog_onbellek


CACHE_KEY       = "oltay_tum_urunler_m1"
CACHE_KEY_STALE = f"{CACHE_KEY}_stale"
CACHE_TTL       = 55 * 60
CACHE_TTL_STALE = 24 * 60 * 60

_EBAT_RE = re.compile(r'\d{3}/\d{2}\s*Z?R\s*\d{2}', re.IGNORECASE)
_DOT_RE  = re.compile(r'20\d{2}')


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


def _para(s: str) -> float:
    """'15000,000000' veya '15000.00' → float"""
    raw = (s or "0").strip()
    return float(raw.replace(".", "").replace(",", ".") if "," in raw else raw)


def _adet(s: str) -> int:
    """'4,00' veya '4' → int"""
    try:
        return int(float((s or "0").strip().replace(",", ".")))
    except ValueError:
        return 0


@katalog_onbellek(CACHE_KEY, CACHE_KEY_STALE)
def oltay_verileri_getir() -> list[LastikUrun]:
    try:
        resp = requests.get(tedarikci_ayari("OLTAY_XML_URL"), timeout=30)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
    except requests.RequestException as e:
        raise ToptanciAramaHatasi("Bağlantı hatası") from e
    except ET.ParseError as e:
        raise ToptanciAramaHatasi("XML parse hatası") from e

    # Rate limit kontrolü
    hata_el = root.find(".//HataMi")
    if hata_el is not None and (hata_el.text or "").strip().lower() in {"true", "1"}:
        raise ToptanciAramaHatasi("Beklenmeyen katalog yanıtı")

    urunler = []
    products = root.findall("Stok")
    if not products:
        products = root.findall(".//{*}Stok")

    for stok in products:
        try:
            aktif = (stok.findtext("Aktiflik_Durumu", "1") or "1").strip()
            if aktif == "0":
                continue

            miktar = _adet(stok.findtext("Adet", "0"))
            if miktar <= 0:
                continue

            fiyat = _para(stok.findtext("Fiyat", "0"))
            if fiyat < 100:
                continue

            name  = (stok.findtext("Urun_Adi", "") or "").strip()
            marka = (stok.findtext("Marka", "") or "").strip()
            sku   = (stok.findtext("Urun_Kodu", "") or "").strip()
            dot   = (stok.findtext("DOT", "") or "").strip()

            if not _EBAT_RE.search(name):
                continue

            urunler.append(LastikUrun(
                toptanci  = "Oltay",
                stok_kodu = sku,
                marka     = marka,
                urun_adi  = name,
                fiyat     = fiyat,
                miktar    = miktar,
                dot       = _DOT_RE.search(dot).group() if _DOT_RE.search(dot) else "",
                mevsim    = mevsim_bul(stok.findtext("Mevsim"), stok.findtext("Season")),
            ))
        except (ValueError, TypeError):
            continue

    cache.set(CACHE_KEY, urunler, CACHE_TTL)
    cache.set(CACHE_KEY_STALE, urunler, CACHE_TTL_STALE)
    print(f"[Oltay] {len(urunler)} ürün DB cache'e yazıldı ({CACHE_TTL // 60} dk)")
    return urunler


def oltay_ara(ebat: str, marka: str = "", mevsim: str = "") -> list[LastikUrun]:
    tum = oltay_verileri_getir()

    ebat_temiz   = ebat.strip().upper().replace(" ", "").replace("/", "").replace("ZR", "R")
    marka_temiz  = marka.strip().upper()
    mevsim_temiz = mevsim.strip()

    sonuclar = []
    for u in tum:
        urun_norm = u.urun_adi.upper().replace(" ", "").replace("/", "").replace("ZR", "R")

        if ebat_temiz and ebat_temiz not in urun_norm:
            continue
        if marka_temiz and marka_temiz not in u.marka.upper() and marka_temiz not in u.urun_adi.upper():
            continue
        # Sorgu sınırı sırasında önceki katalogdaki ürünleri de sınıflandır.
        u = replace(u, mevsim=mevsim_bul(u.mevsim, model=u.urun_adi))
        if mevsim_temiz and mevsim_temiz.lower() not in u.mevsim.lower():
            continue

        sonuclar.append(u)

    sonuclar.sort(key=lambda x: x.fiyat)
    return sonuclar
