"""
Keskin Lastik XML Servisi

XML 60 dakikada bir çekilebilir (rate limit).
Django DB cache kullanılır — tüm worker'lar aynı cache'i paylaşır.

XML yapısı:
    <Stoklar>
      <Stok>
        <PrcCode>CONTI-13010</PrcCode>
        <ACIKLAMA>175/70/13 82T ECO CONTACT 6</ACIKLAMA>
        <Brand>CONTINENTAL</Brand>
        <KATEGORİ>BİNEK</KATEGORİ>
        <MEVSIM>YAZ</MEVSIM>          ← YAZ | KIŞ | 4 MEVSİM
        <DOT>2026</DOT>
        <BAYI>3322</BAYI>
        <ADET>4.00</ADET>             ← veya "20+"
        <SEARCHKEYWORDS>175/70/13,1757013</SEARCHKEYWORDS>
      </Stok>
    </Stoklar>

Ebat formatı: "175/70/13" (R yok, eğik çizgili)
"""

from .ebat import ebat_eslesir, standart_ebat
import requests
import xml.etree.ElementTree as ET
from dataclasses import dataclass


from .mevsim import mevsim_bul
from .tedarikci_ayarlari import tedarikci_ayari
from .degerler import atla, fiyat_oku, stok_oku
from .katalog_onbellek import ToptanciAramaHatasi, katalog_kaydet, katalog_onbellek


CACHE_KEY       = "keskin_tum_urunler_m1"
CACHE_KEY_STALE = f"{CACHE_KEY}_stale"
CACHE_TTL       = 55 * 60
CACHE_TTL_STALE = 24 * 60 * 60

SUBE_ALANLARI = [
    "MERKEZ_ADET", "MASLAK_ADET", "BOSTANCI_ADET", "LEVENT_ADET",
    "ANKARA_ADET", "BURSA_ADET", "SEYRANTEPE_ADET", "İZMİR_ADET",
    "HADIMKOY_ADET", "SEKERPINAR_ADET",
]


@dataclass
class LastikUrun:
    toptanci:       str
    stok_kodu:      str
    marka:          str
    urun_adi:       str
    fiyat:          float
    miktar:         int
    dot:            str
    mevsim:         str
    kategori:       str = ""
    searchkeywords: str = ""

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
def keskin_verileri_getir() -> list[LastikUrun]:
    try:
        resp = requests.get(tedarikci_ayari("KESKIN_XML_URL"), timeout=60)
        resp.raise_for_status()
        content = resp.content.lstrip(b'\xef\xbb\xbf')
        root = ET.fromstring(content)
    except requests.RequestException as e:
        raise ToptanciAramaHatasi("Bağlantı hatası") from e
    except ET.ParseError as e:
        raise ToptanciAramaHatasi("XML parse hatası") from e

    # Rate limit kontrolü
    if root.tag != "Stoklar":
        raise ToptanciAramaHatasi("Beklenmeyen katalog yanıtı")

    urunler = []
    for stok in root.findall("Stok"):
        try:
            fiyat = fiyat_oku(stok.findtext("BAYI", "0") or "0")
            if fiyat < 100:
                atla("fiyat")
                continue

            # Stok: önce ADET, 0 ise şubeleri topla
            adet = stok_oku(stok.findtext("ADET", "0") or "0")
            if adet <= 0:
                for sube in SUBE_ALANLARI:
                    adet += stok_oku(stok.findtext(sube, "0") or "0")
            if adet <= 0:
                atla("stoksuz")
                continue

            urunler.append(LastikUrun(
                toptanci       = "Keskin Lastik",
                stok_kodu      = (stok.findtext("PrcCode",       "") or "").strip(),
                marka          = (stok.findtext("Brand",         "") or "").strip(),
                urun_adi       = (stok.findtext("ACIKLAMA",      "") or "").strip(),
                fiyat          = fiyat,
                miktar         = int(adet),
                dot            = (stok.findtext("DOT",           "") or "").strip(),
                mevsim         = mevsim_bul(stok.findtext("MEVSIM"), stok.findtext("ACIKLAMA")),
                kategori       = (stok.findtext("KATEGORİ",      "") or "").strip(),
                searchkeywords = (stok.findtext("SEARCHKEYWORDS","") or "").upper(),
            ))
        except (ValueError, TypeError):
            continue

    katalog_kaydet(urunler, CACHE_KEY, CACHE_TTL, CACHE_KEY_STALE, CACHE_TTL_STALE)
    print(f"[Keskin Lastik] {len(urunler)} ürün DB cache'e yazıldı ({CACHE_TTL // 60} dk)")
    return urunler


def keskin_ara(ebat: str, marka: str = "", mevsim: str = "") -> list[LastikUrun]:
    tum_urunler = keskin_verileri_getir()

    ebat = standart_ebat(ebat)
    marka_upper  = marka.strip().upper()
    mevsim_temiz = mevsim.strip().lower()

    sonuclar = []
    for u in tum_urunler:
        if ebat and not (ebat_eslesir(ebat, u.urun_adi) or ebat_eslesir(ebat, u.searchkeywords)):
            continue

        if marka_upper and (marka_upper not in u.marka.upper() and marka_upper not in u.urun_adi.upper()):
            continue

        if mevsim_temiz and mevsim_temiz not in u.mevsim.lower():
            continue

        sonuclar.append(u)

    sonuclar.sort(key=lambda x: x.fiyat)
    return sonuclar
