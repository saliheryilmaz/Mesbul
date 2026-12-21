"""Toptancı bağlantılarını ölçer. Adresler ve kimlik bilgileri panele taşınmaz."""
from collections import Counter
import logging
import math
import re
from time import monotonic

from django.conf import settings
from django.core.cache import cache
from django.core.mail import EmailMessage, get_connection
from django.utils import timezone

from .degerler import atlanan
from .models import ToptanciDurumu

logger = logging.getLogger(__name__)


def kaynak_aktif(ad, ayar):
    # Simetri erişimi sunucunun çıkış IP’sine bağlı. İlk açılışta katalog testi gerekir.
    return ayar.aktif if ayar is not None else ad != "Simetri"


def acik_kaynaklar(kaynaklar):
    ayarlar = ToptanciDurumu.objects.in_bulk()
    return [ad for ad in kaynaklar if kaynak_aktif(ad, ayarlar.get(ad))]


def fiyat_gecerli(u):
    return math.isfinite(u.fiyat) and round(u.fiyat, 2) > 0


def dot_yili(dot):
    match = re.search(r"20\d{2}", str(dot or ""))
    return int(match[0]) if match else 0


def durum_anahtari(modul):
    return "saglik:" + modul


def bildir(modul, sorun):
    if not settings.EMAIL_HOST_USER or not settings.EMAIL_HOST_PASSWORD:
        return
    kod = sorun.replace(" ", "_")
    if not cache.add(f"uyari:{modul}:{kod}", True, 3600):
        return
    from .views import TOPTANCI_ARAMALARI
    ad = next((ad for ad, ara in TOPTANCI_ARAMALARI.items() if ara.__module__ == modul), None)
    if not ad:
        return
    try:
        EmailMessage(
            subject=f"MesBul · {ad} bağlantı uyarısı",
            body=f"{ad} · {sorun}. Toptancı kontrol merkezini kontrol edin.",
            to=[settings.DESTEK_ALICI_EMAIL], connection=get_connection(timeout=5),
        ).send()
    except Exception:
        logger.warning("Kontrol merkezi bildirimi gönderilemedi (%s)", ad)


def olc(indir, *args, ebat="", **kwargs):
    anahtar = durum_anahtari(indir.__module__)
    basla = monotonic()
    sayac = Counter()
    token = atlanan.set(sayac)
    try:
        urunler = indir(*args, **kwargs)
    except Exception:
        kaydet(anahtar, indir.__module__, basla, None, ebat, sayac)
        raise
    finally:
        atlanan.reset(token)
    kaydet(anahtar, indir.__module__, basla, urunler, ebat, sayac)
    return urunler


def kaydet(anahtar, modul, basla, urunler, ebat, sayac):
    # İzleme katmanındaki arıza, başarılı bir fiyat sorgusunu düşürmesin.
    try:
        onceki = cache.get(anahtar) or {}
        veri = dict(onceki, sure=round(monotonic() - basla, 2), deneme=timezone.now())
        sorun = ""
        if urunler is None:
            sorun = "Bağlantı veya veri hatası"
        else:
            eski = onceki.get("adet") if onceki.get("ebat") == ebat else None
            veri.update(
                adet=len(urunler), eski=eski, zaman=timezone.now(), ebat=ebat,
                dot=sum(not dot_yili(u.dot) for u in urunler),
                mevsim=sum(not u.mevsim for u in urunler),
                fiyat=sayac["fiyat"] + sum(not fiyat_gecerli(u) for u in urunler),
                stoksuz=sayac["stoksuz"] + sum(u.miktar <= 0 for u in urunler),
            )
            if not ebat and not urunler:
                sorun = "Boş katalog"
            elif eski and len(urunler) < eski / 2:
                sorun = "Ürün sayısı yarıdan fazla azaldı"
        veri["sorun"] = sorun
        cache.set(anahtar, veri, timeout=30 * 86400)
        if sorun:
            bildir(modul, sorun)
    except Exception:
        logger.warning("Kaynak ölçümü kaydedilemedi (%s)", modul)


def durumlar(kaynaklar):
    anahtarlar = {ad: durum_anahtari(ara.__module__) for ad, ara in kaynaklar.items()}
    veriler = cache.get_many(anahtarlar.values())
    return {ad: veriler.get(key, {}) for ad, key in anahtarlar.items()}
