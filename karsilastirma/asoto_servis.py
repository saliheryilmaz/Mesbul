"""
AS Otomotiv XML Servisi (b2bstore.com)

XML yapısı:
    <Node>
      <Product>
        <ProductName>185/60 R15 84T MP93 NORDİCCA MATADOR TL</ProductName>
        <Brand>matador</Brand>
        <ProductCode>L-MAT15854600000</ProductCode>
        <pricePlusTax>2251.85</pricePlusTax>
        <Price>1876.55</Price>
        <TaxRatio>20</TaxRatio>
        <StockNumber>4</StockNumber>
        <Season>Winter</Season>
        <ProductionDate>2021</ProductionDate>
        <ProductTypeCode>Lastik</ProductTypeCode>
        <Category1>KIŞ LASTİK</Category1>
      </Product>
      ...
    </Node>

NOT: StockNumber = 0 olanlar atlanır.
     pricePlusTax (KDV dahil) kullanılır.
     ProductTypeCode != Lastik olanlar atlanır.
     Django DB cache kullanılır.
"""

import re
import requests
import xml.etree.ElementTree as ET
from dataclasses import dataclass


from .mevsim import mevsim_bul
from .tedarikci_ayarlari import tedarikci_ayari
from .ebat import BOYUT, ebat_eslesir, standart_ebat
from .degerler import atla, fiyat_oku, stok_oku
from .katalog_onbellek import ToptanciAramaHatasi, katalog_kaydet, katalog_onbellek


CACHE_KEY       = "asoto_tum_urunler_v4_m1"
CACHE_KEY_STALE = f"{CACHE_KEY}_stale"
CACHE_TTL       = 55 * 60
CACHE_TTL_STALE = 24 * 60 * 60

# 205/55R16 veya 205/55 R16 veya 155/ R12
_EBAT_RE = re.compile(
    r'\d{3}/\d{2}\s*R\d{2}'
    r'|\d{3}/\s*R\d{2}',
    re.IGNORECASE
)
_DOT_RE = re.compile(r'20\d{2}')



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


def _txt(el, tag: str) -> str:
    return (el.findtext(tag, "") or "").strip()


@katalog_onbellek(CACHE_KEY, CACHE_KEY_STALE)
def asoto_verileri_getir() -> list[LastikUrun]:
    try:
        resp = requests.get(tedarikci_ayari("ASOTO_XML_URL"), timeout=40)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
    except requests.RequestException as e:
        raise ToptanciAramaHatasi("Bağlantı hatası") from e
    except ET.ParseError as e:
        raise ToptanciAramaHatasi("XML parse hatası") from e

    urunler = []
    products = root.findall("Product")
    if not products:
        products = root.findall(".//{*}Product")

    for p in products:
        try:
            # Sadece lastik ürünleri al
            tip = _txt(p, "ProductTypeCode").lower()
            if tip and "lastik" not in tip:
                continue

            miktar = stok_oku(_txt(p, "StockNumber") or "0")
            if miktar <= 0:
                atla("stoksuz")
                continue

            # KDV dahil fiyat tercih edilir
            fiyat_str = _txt(p, "pricePlusTax") or _txt(p, "Price") or "0"
            fiyat = fiyat_oku(fiyat_str)
            if fiyat < 100:
                atla("fiyat")
                continue

            name     = _txt(p, "ProductName")
            marka    = _txt(p, "Brand")
            sku      = _txt(p, "ProductCode")
            season   = _txt(p, "Season")
            dot      = _txt(p, "ProductionDate")
            category = _txt(p, "Category1")

            # Ebat kontrolü
            if not (BOYUT.search(name) or _EBAT_RE.search(name)):
                continue

            # Marka capitalize
            if marka:
                marka = " ".join(w.capitalize() for w in marka.split())

            urunler.append(LastikUrun(
                toptanci  = "AS Oto",
                stok_kodu = sku,
                marka     = marka,
                urun_adi  = name,
                fiyat     = fiyat,
                miktar    = miktar,
                dot       = _DOT_RE.search(dot).group() if _DOT_RE.search(dot) else "",
                mevsim    = mevsim_bul(season, category, name),
            ))
        except (ValueError, TypeError):
            continue

    katalog_kaydet(urunler, CACHE_KEY, CACHE_TTL, CACHE_KEY_STALE, CACHE_TTL_STALE)
    print(f"[AS Oto] {len(urunler)} ürün DB cache'e yazıldı ({CACHE_TTL // 60} dk)")
    return urunler


def asoto_ara(ebat: str, marka: str = "", mevsim: str = "") -> list[LastikUrun]:
    tum = asoto_verileri_getir()

    ebat_temiz = standart_ebat(ebat)
    marka_temiz  = marka.strip().upper()
    mevsim_temiz = mevsim.strip()

    sonuclar = []
    for u in tum:

        if ebat_temiz and not ebat_eslesir(ebat_temiz, u.urun_adi):
            continue
        if marka_temiz and marka_temiz not in u.marka.upper() and marka_temiz not in u.urun_adi.upper():
            continue
        if mevsim_temiz and mevsim_temiz.lower() not in u.mevsim.lower():
            continue

        sonuclar.append(u)

    sonuclar.sort(key=lambda x: x.fiyat)
    return sonuclar
