import json
import logging
import os
import requests
from decimal import Decimal, InvalidOperation
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait
from hashlib import sha256
from threading import Lock
from django.db import DatabaseError, connections

from django.shortcuts import render, redirect, get_object_or_404
from django.views import View
from django.http import JsonResponse
from django.core.cache import caches
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.utils import timezone
from django.views.decorators.gzip import gzip_page
from django.views.decorators.http import require_POST

from .uspa_servis        import uspa_ara
from .keskin_servis      import keskin_ara
from .otosemih_servis    import otosemih_ara
from .netlastik_servis   import netlastik_ara
from .lastsis_servis     import lastsis_ara
from .dincbay_servis     import dincbay_ara
from .degeras_servis     import degeras_ara
from .art4_servis        import art4_ara
from .simetri_servis     import simetri_ara
from .yilkarlas_servis   import yilkarlas_ara
from .oltay_servis       import oltay_ara
from .asoto_servis       import asoto_ara
from .karaoglu_servis    import karaoglu_ara
from .cakiroglu_servis   import cakiroglu_ara
from .ayko_servis        import ayko_ara
from .halilyilmaz_servis import CACHE_KEY as HALILYILMAZ_KATALOG_KEY
from .halilyilmaz_servis import halilyilmaz_ara
from .mollaoglu_servis   import mollaoglu_ara
from .katalog_onbellek import toptanci_sorgula
from .sozluk import LastikKodlari
from .models import LastikTerimi, AramaGecmisi, Abonelik, Odeme, Notlar, ToptanciIskonto


logger = logging.getLogger(__name__)
ARAMA_CACHE_TTL = 120


class AbonelikGerekli(LoginRequiredMixin):
    """
    Giriş yapılmamış kullanıcıları ana sayfaya (modal ile) yönlendirir.
    Giriş yapılmış ama aboneliği olmayan veya süresi dolmuş
    kullanıcıları bilgilendirme sayfasına yönlendirir.
    """
    login_url = '/'
    redirect_field_name = 'next'

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()

        if not request.user.is_staff:
            try:
                abonelik = request.user.abonelik
                if not abonelik.erisim_var_mi:
                    return render(request, "karsilastirma/abonelik_bitti.html", {
                        "bitis": abonelik.bitis,
                        "plan":  abonelik.plan,
                    }, status=403)
            except Abonelik.DoesNotExist:
                return render(request, "karsilastirma/abonelik_bitti.html", {
                    "bitis": None,
                    "plan":  None,
                }, status=403)

        return super(LoginRequiredMixin, self).dispatch(request, *args, **kwargs)

# ── Marka normalize ──────────────────────────────────────────────────────────

# Bilinen yazım varyantlarını canonical forma eşle
# Anahtar: küçük harf + boşluk normalize edilmiş → Değer: gösterilecek isim
MARKA_ESLESME = {
    # ── Continental ──
    "continental":       "Continental",
    "continenta":        "Continental",
    "contintental":      "Continental",
    "continetal":        "Continental",
    "contiental":        "Continental",
    "conti":             "Continental",
    "contı":             "Continental",

    # ── Bridgestone ──
    "bridgestone":       "Bridgestone",
    "bridgeston":        "Bridgestone",
    "bridgstonne":       "Bridgestone",
    "brigdestone":       "Bridgestone",

    # ── Michelin ──
    "michelin":          "Michelin",
    "michellin":         "Michelin",
    "michlin":           "Michelin",

    # ── Pirelli ──
    "pirelli":           "Pirelli",
    "pirrelli":          "Pirelli",
    "pireli":            "Pirelli",

    # ── Goodyear ──
    "goodyear":          "Goodyear",
    "good year":         "Goodyear",
    "goodyear dunlop":   "Goodyear",

    # ── Dunlop ──
    "dunlop":            "Dunlop",

    # ── Hankook ──
    "hankook":           "Hankook",
    "han kook":          "Hankook",
    "hankuk":            "Hankook",

    # ── Yokohama ──
    "yokohama":          "Yokohama",
    "yokahoma":          "Yokohama",

    # ── Falken ──
    "falken":            "Falken",

    # ── Kumho ──
    "kumho":             "Kumho",

    # ── Lassa ──
    "lassa":             "Lassa",

    # ── Petlas ──
    "petlas":            "Petlas",

    # ── Maxxis ──
    "maxxis":            "Maxxis",

    # ── Toyo ──
    "toyo":              "Toyo",
    "toyo tires":        "Toyo",

    # ── Uniroyal ──
    "uniroyal":          "Uniroyal",

    # ── Nokian ──
    "nokian":            "Nokian",
    "nokian tyres":      "Nokian",

    # ── BFGoodrich ──
    "bfgoodrich":        "BFGoodrich",
    "bf goodrich":       "BFGoodrich",
    "bf-goodrich":       "BFGoodrich",

    # ── Apollo ──
    "apollo":            "Apollo",

    # ── Debica / Dębica ──
    "debica":            "Debica",
    "dębica":            "Debica",
    "debıca":            "Debica",

    # ── Dayton ──
    "dayton":            "Dayton",

    # ── Barum ──
    "barum":             "Barum",

    # ── Firestone ──
    "firestone":         "Firestone",

    # ── Nexen ──
    "nexen":             "Nexen",

    # ── Starmaxx ──
    "starmaxx":          "Starmaxx",

    # ── Linglong ──
    "linglong":          "Linglong",
    "ling long":         "Linglong",

    # ── Triangle ──
    "triangle":          "Triangle",

    # ── Kormoran ──
    "kormoran":          "Kormoran",

    # ── Tigar ──
    "tigar":             "Tigar",

    # ── Fulda ──
    "fulda":             "Fulda",

    # ── Kleber ──
    "kleber":            "Kleber",

    # ── Vredestein ──
    "vredestein":        "Vredestein",

    # ── General ──
    "general":           "General",
    "general tire":      "General",

    # ── Cooper ──
    "cooper":            "Cooper",

    # ── Sailun ──
    "sailun":            "Sailun",

    # ── Sava ──
    "sava":              "Sava",

    # ── Matador ──
    "matador":           "Matador",

    # ── Semperit ──
    "semperit":          "Semperit",

    # ── Riken ──
    "riken":             "Riken",

    # ── Giti ──
    "giti":              "Giti",

    # ── Leao ──
    "leao":              "Leao",

    # ── Westlake ──
    "westlake":          "Westlake",

    # ── Goodride ──
    "goodride":          "Goodride",

    # ── Nankang ──
    "nankang":           "Nankang",

    # ── Accelera ──
    "accelera":          "Accelera",

    # ── Gripmax ──
    "gripmax":           "Gripmax",

    # ── Milestone ──
    "milestone":         "Milestone",

    # ── Minerva ──
    "minerva":           "Minerva",

    # ── Windforce ──
    "windforce":         "Windforce",

    # ── Wintech ──
    "wintech":           "Wintech",

    # ── Doublestar ──
    "doublestar":        "Doublestar",

    # ── Comforser ──
    "comforser":         "Comforser",

    # ── Laufenn ──
    "laufenn":           "Laufenn",

    # ── Zeetex ──
    "zeetex":            "Zeetex",

    # ── Mazzini ──
    "mazzini":           "Mazzini",

    # ── Torque ──
    "torque":            "Torque",

    # ── Haida ──
    "haida":             "Haida",

    # ── Austone ──
    "austone":           "Austone",

    # ── Aplus ──
    "aplus":             "Aplus",

    # ── Cachland ──
    "cachland":          "Cachland",
}

def _normalize_marka(marka: str) -> str:
    """Marka adını normalize eder: whitespace temizle, Türkçe karakter düzelt, küçük harfe çevir, eşleşme tablosuna bak."""
    if not marka:
        return marka
    temiz = " ".join(marka.strip().split())  # çoklu boşlukları tek yap
    # Türkçe büyük İ → i, I → ı, Ş → ş vb. için özel lower
    tr_map = str.maketrans("İIŞĞÜÖÇ", "iışğüöç")
    anahtar = temiz.translate(tr_map).lower()
    if anahtar in MARKA_ESLESME:
        return MARKA_ESLESME[anahtar]
    # Eşleşme yoksa: İlk harf büyük, geri kalanı küçük (CONTINENTAL → Continental)
    # title() yerine capitalize() — çok kelimeli markalarda her kelime büyük
    return " ".join(w.capitalize() for w in temiz.split())


# Toptancı B2B portal linkleri ve logo bilgileri
B2B_LINKLER = {
    "USPA Lastik":   {"url": "https://www.uspalastik.com",  "logo": "toptancilar/uspa1.png"},
    "Keskin Lastik": {"url": "https://keskinlastik.com",    "logo": "toptancilar/keskin0.png"},
    "OtoSemih":      {"url": "https://www.otosemih.com.tr", "logo": "toptancilar/otosemih.png"},
    "NetLastik":     {"url": "https://www.netlastik.com",   "logo": "toptancilar/eksililogo.avif"},
    "Lastsis":       {"url": "https://panel.lastsis.com",   "logo": "toptancilar/yocar0.png"},
    "Dinçbay":       {"url": "http://95.13.23.154:9015",    "logo": "toptancilar/dincbaylogo.png"},
    "Degeras":       {"url": "https://netclick-apis.degeras.com", "logo": "toptancilar/degeras.png"},
    "Art4":          {"url": "https://xml1.xmlbankasi.com",  "logo": "toptancilar/art4.png"},
    "Simetri":       {"url": "https://xml.continentaldas.com", "logo": "toptancilar/simetri.png"},
    "Yılkarlas":     {"url": "https://connect.b2bstore.com",   "logo": "toptancilar/yilkarlas.jpeg"},
    "Oltay":         {"url": "https://www.oltaylastik.com",    "logo": "toptancilar/oltayfoto.jpg"},
    "AS Oto":        {"url": "https://asotolastik.com",        "logo": "toptancilar/asoto.jpg"},
    "Karaoğlu":      {"url": "https://www.b2bkaraoglulastik.com", "logo": "toptancilar/karaoglu-logo.png"},
    "Çakıroğlu":     {"url": "https://next.paflima.com",         "logo": "toptancilar/cakiroglu.png"},
    "Ayko":          {"url": "https://next.paflima.com",         "logo": "toptancilar/ayko.png"},
    "Halil Yılmaz":  {"url": "https://next.paflima.com",         "logo": "toptancilar/halilyilmaz.png"},
    "Mollaoğlu":     {"url": "https://bayi.mollaoglu.com.tr",     "logo": "toptancilar/mollaoglu.png"},
}


TOPTANCI_ARAMALARI = {
    "USPA Lastik": uspa_ara,
    "Keskin Lastik": keskin_ara,
    "OtoSemih": otosemih_ara,
    "NetLastik": netlastik_ara,
    "Lastsis": lastsis_ara,
    "Dinçbay": dincbay_ara,
    "Degeras": degeras_ara,
    "Art4": art4_ara,
    "Simetri": simetri_ara,
    "Yılkarlas": yilkarlas_ara,
    "Oltay": oltay_ara,
    "AS Oto": asoto_ara,
    "Karaoğlu": karaoglu_ara,
    "Çakıroğlu": cakiroglu_ara,
    "Ayko": ayko_ara,
    "Halil Yılmaz": halilyilmaz_ara,
    "Mollaoğlu": mollaoglu_ara,
}


def _meslas_stok(ebat, marka, mevsim, min_dot):
    token = os.getenv("MESBUL_STOK_TOKEN", "").strip()
    if not token:
        return [], False
    try:
        response = requests.get(
            "https://mesdia.com.tr/mesbul/api/stok/",
            headers={"Authorization": f"Bearer {token}"},
            params={"ebat": ebat, "marka": marka, "mevsim": mevsim, "min_dot": min_dot},
            timeout=(2, 4), allow_redirects=False,
        )
        response.raise_for_status()
        urunler = response.json()["urunler"]
        for urun in urunler:
            urun["adet"] = Decimal(urun["adet"])
            if urun["satis_fiyati"] is not None:
                urun["satis_fiyati"] = Decimal(urun["satis_fiyati"])
        return urunler, False
    except (requests.RequestException, ValueError, KeyError, TypeError, InvalidOperation):
        logger.warning("MesDia stok sorgusu tamamlanamadı")
        return [], True


# Her Gunicorn worker'ında aynı ebat/kaynak için tek istek çalıştır.
_ARAMA_HAVUZU = ThreadPoolExecutor(max_workers=24, thread_name_prefix="fiyat")
_ARAMA_KILIDI = Lock()
_devam_eden_aramalar = {}
ARAMA_BEKLEME = 4


def _kaynak_sorgula(isim, ebat, anahtar):
    try:
        arama_cache = caches["arama_sonuclari"]
        onceki = arama_cache.get(anahtar)
        if onceki is not None:
            return onceki
        urunler, yedek = toptanci_sorgula(TOPTANCI_ARAMALARI[isim], ebat)
        if not yedek:
            try:
                arama_cache.add(anahtar, urunler, timeout=ARAMA_CACHE_TTL)
            except DatabaseError:
                logger.warning("%s arama sonucu önbelleğe yazılamadı", isim)
        return urunler
    finally:
        connections.close_all()
        with _ARAMA_KILIDI:
            _devam_eden_aramalar.pop(anahtar, None)


def _tum_toptancilarda_ara(ebat: str) -> tuple[list, list]:
    anahtarlar = {
        isim: f"arama:v1:{sha256(f'{isim}:{ebat}'.encode()).hexdigest()}"
        for isim in TOPTANCI_ARAMALARI
    }
    if "Halil Yılmaz" in anahtarlar:
        anahtarlar["Halil Yılmaz"] += f":{HALILYILMAZ_KATALOG_KEY}"
    arama_cache = caches["arama_sonuclari"]
    gruplar = arama_cache.get_many(anahtarlar.values())
    eksikler = [isim for isim, anahtar in anahtarlar.items() if anahtar not in gruplar]
    hatali_toptancilar = []

    futures = {}
    with _ARAMA_KILIDI:
        for isim in eksikler:
            anahtar = anahtarlar[isim]
            future = _devam_eden_aramalar.get(anahtar)
            if future is None:
                if len(_devam_eden_aramalar) >= 48:
                    hatali_toptancilar.append(isim)
                    continue
                future = _ARAMA_HAVUZU.submit(_kaynak_sorgula, isim, ebat, anahtar)
                _devam_eden_aramalar[anahtar] = future
            futures[future] = isim

    # Geç gelen teklifler arka planda önbelleğe yazılır.
    bekleme = min(ARAMA_BEKLEME, 0.5) if gruplar else ARAMA_BEKLEME
    hazir, bekleyen = wait(futures, timeout=bekleme)
    hatali_toptancilar.extend(futures[f] for f in bekleyen)
    for future in hazir:
        isim = futures[future]
        try:
            gruplar[anahtarlar[isim]] = future.result()
        except Exception as hata:
            logger.warning("%s araması başarısız: %s", isim, type(hata).__name__)
            hatali_toptancilar.append(isim)

    tum_sonuclar = [urun for grup in gruplar.values() for urun in grup]
    tum_sonuclar.sort(key=lambda urun: urun.fiyat)
    return tum_sonuclar, hatali_toptancilar


class AramaView(View):
    """
    Giriş yapılmamış kullanıcılara landing sayfası göster.
    Giriş yapılmış kullanıcılara arama sayfası göster.
    """
    template_name      = "karsilastirma/arama.html"
    landing_template   = "karsilastirma/landing.html"

    def get(self, request):
        # Giriş yapılmamışsa → landing
        if not request.user.is_authenticated:
            login_hata = request.GET.get("login_hata", "")
            return render(request, self.landing_template, {
                "toptancilar": sorted(TOPTANCI_ARAMALARI, key=str.casefold),
                "login_hata": login_hata,
                "login_u":    request.GET.get("u", ""),
            })

        # Abonelik kontrolü
        if not request.user.is_staff:
            try:
                abonelik = request.user.abonelik
                if not abonelik.erisim_var_mi:
                    return render(request, "karsilastirma/abonelik_bitti.html", {
                        "bitis": abonelik.bitis,
                        "plan":  abonelik.plan,
                    }, status=403)
            except Abonelik.DoesNotExist:
                return render(request, "karsilastirma/abonelik_bitti.html", {
                    "bitis": None,
                    "plan":  None,
                }, status=403)

        gecmis     = AramaGecmisi.objects.filter(kullanici=request.user)[:8]
        login_hata = request.GET.get("login_hata", "")

        return render(request, self.template_name, {
            "gecmis":      gecmis,
            "toptancilar": sorted(TOPTANCI_ARAMALARI, key=str.casefold),
            "b2b_linkler": B2B_LINKLER,
            "modal_acik":  bool(login_hata),
            "login_hata":  login_hata,
            "login_u":     request.GET.get("u", ""),
            "demo_mod": (
                request.user.is_authenticated
                and not request.user.is_staff
                and hasattr(request.user, 'abonelik')
                and request.user.abonelik.plan == "demo"
            ),
        })


class SozlukView(AbonelikGerekli, View):
    def get(self, request):
        terimler = list(LastikTerimi.objects.all())
        sorgu = request.GET.get("q", "").strip()
        if sorgu:
            parcalar = LastikKodlari(terimler).parcala(sorgu)
            ids = {int(pk) for p in parcalar for pk in p.get("ids", "").split(",") if pk}
            terimler = [t for t in terimler if t.pk in ids or sorgu.casefold() in
                        f"{t.kod} {t.get_kategori_display()} {t.kisa_aciklama}".casefold()]
        return render(request, "karsilastirma/sozluk.html", {"terimler": terimler, "q": sorgu})


class SonuclarView(AbonelikGerekli, View):
    template_name = "karsilastirma/sonuclar.html"

    @method_decorator(gzip_page)
    def post(self, request):
        ebat    = request.POST.get("ebat",    "").strip()
        marka   = request.POST.get("marka",   "").strip()
        mevsim  = request.POST.get("mevsim",  "").strip()
        min_dot = request.POST.get("min_dot", "").strip()

        if not ebat:
            return render(request, "karsilastirma/arama.html",
                          {"hata": "Lütfen lastik ebatını girin.", "toptancilar": sorted(TOPTANCI_ARAMALARI, key=str.casefold)})

        # Marka, mevsim ve DOT seçimleri ham toptancı sonuçlarından uygulanır.
        sonuclar, hatali_toptancilar = _tum_toptancilarda_ara(ebat)

        # Marka adlarını normalize et (CONTINENTAL, Continenta → Continental)
        for u in sonuclar:
            u.marka = _normalize_marka(u.marka)

        # Marka filtresi (case-insensitive)
        if marka:
            marka_lower = marka.lower()
            sonuclar = [u for u in sonuclar if marka_lower in u.marka.lower()]

        # DOT filtresi
        if min_dot:
            try:
                min_dot_int = int(min_dot)
                def dot_gecerli(u):
                    dot = str(u.dot).strip()
                    if not dot or dot == "0":
                        return True
                    m = re.search(r'20\d{2}', dot)
                    if m:
                        return int(m.group()) >= min_dot_int
                    return True
                sonuclar = [u for u in sonuclar if dot_gecerli(u)]
            except ValueError:
                pass

        AramaGecmisi.objects.create(
            kullanici=request.user if request.user.is_authenticated else None,
            ebat=ebat,
            marka=marka,
            mevsim=mevsim,
            sonuc_sayisi=len(sonuclar),
        )

        en_ucuz_fiyat = sonuclar[0].fiyat if sonuclar else None

        toptanci_sayilari = dict(Counter(s.toptanci for s in sonuclar))

        # Marka listesi: normalize edilmiş, case-insensitive unique, sıralı
        # lower() → canonical form dict ile duplicate'ları kesin engelle
        _marka_dict: dict[str, str] = {}
        for s in sonuclar:
            if s.marka and s.marka not in ("—", "Diğer", "Diger", ""):
                key = s.marka.lower().strip()
                if key not in _marka_dict:
                    _marka_dict[key] = s.marka
        marka_listesi = sorted(_marka_dict.values())

        # İskonto bilgilerini dict olarak hazırla: {toptanci_adi: iskonto_metni}
        iskontolar = {
            i.toptanci_adi: i.iskonto_metni
            for i in ToptanciIskonto.objects.filter(kullanici=request.user)
            if i.iskonto_metni
        }

        terimler = list(LastikTerimi.objects.all())
        kodlar = LastikKodlari(terimler)
        for urun in sonuclar:
            urun.kod_parcalari = kodlar.parcala(urun.urun_adi or "")

        yerel_stok, stok_hatasi = _meslas_stok(ebat, marka, mevsim, min_dot)
        return render(request, self.template_name, {
            "sonuclar":           sonuclar,
            "yerel_stok": yerel_stok,
            "stok_hatasi": stok_hatasi,
            "ebat":               ebat,
            "marka":              marka,
            "mevsim":             mevsim,
            "min_dot":            min_dot,
            "en_ucuz_fiyat":      en_ucuz_fiyat,
            "sonuc_sayisi":       len(sonuclar),
            "toptanci_sayilari":  toptanci_sayilari,
            "marka_listesi":      marka_listesi,
            "b2b_linkler":        B2B_LINKLER,
            "hatali_toptancilar": hatali_toptancilar,
            "iskontolar":         iskontolar,
            "sozluk": {t.pk: [t.kod, t.get_kategori_display(), t.kisa_aciklama, t.detayli_aciklama]
                       for t in terimler},
            "demo_mod":           (
                hasattr(request.user, 'abonelik') and
                request.user.abonelik.plan == "demo"
            ) if not request.user.is_staff else False,
        })


class GirisView(View):
    template_name = "karsilastirma/giris.html"

    def get(self, request):
        # Artık bu sayfa sadece fallback — modal olan ana sayfaya yönlendir
        if request.user.is_authenticated:
            if not request.user.is_staff:
                try:
                    abonelik = request.user.abonelik
                    if not abonelik.erisim_var_mi:
                        return render(request, "karsilastirma/abonelik_bitti.html", {
                            "bitis": abonelik.bitis,
                            "plan":  abonelik.plan,
                        }, status=403)
                except Abonelik.DoesNotExist:
                    return render(request, "karsilastirma/abonelik_bitti.html", {
                        "bitis": None,
                        "plan":  None,
                    }, status=403)
            return redirect('arama')
        return redirect('arama')  # Giriş modali ana sayfada açılacak

    def post(self, request):
        kullanici_adi = request.POST.get("kullanici_adi", "").strip()
        sifre         = request.POST.get("sifre", "").strip()
        next_url      = request.POST.get("next", "/").strip() or "/"

        kullanici = authenticate(request, username=kullanici_adi, password=sifre)
        if kullanici is not None:
            login(request, kullanici)

            # Abonelik kontrolü: süresi dolmuşsa bilgilendirme sayfası
            if not kullanici.is_staff:
                try:
                    abonelik = kullanici.abonelik
                    if not abonelik.erisim_var_mi:
                        return render(request, "karsilastirma/abonelik_bitti.html", {
                            "bitis": abonelik.bitis,
                            "plan":  abonelik.plan,
                        }, status=403)

                    # ── Tek oturum kontrolü (demo ve deneme kullanıcılar muaf) ─────
                    if abonelik.plan not in ("demo", "deneme"):
                        # Session'ı hemen DB'ye yaz — key'in garantili olması için
                        request.session.save()
                        yeni_key = request.session.session_key

                        # Önceki aktif session varsa DB'den sil
                        eski_key = abonelik.session_key
                        if eski_key and eski_key != yeni_key:
                            from django.contrib.sessions.backends.db import SessionStore
                            try:
                                SessionStore(eski_key).delete()
                            except Exception:
                                pass

                        # Yeni session key'i kaydet
                        abonelik.session_key = yeni_key or ""
                        abonelik.save(update_fields=["session_key"])
                    # ─────────────────────────────────────────────────────

                except Abonelik.DoesNotExist:
                    return render(request, "karsilastirma/abonelik_bitti.html", {
                        "bitis": None,
                        "plan":  None,
                    }, status=403)

            return redirect(next_url)
        else:
            # Hatalı giriş → ana sayfaya dön, modal hata ile açık gelsin
            return redirect(f'/?login_hata=1&u={kullanici_adi}')


@method_decorator(staff_member_required(login_url='giris'), name='dispatch')
class KullaniciEkleView(View):
    """Yeni kullanıcı oluştur + abonelik ata. Sadece staff."""

    def post(self, request):
        from .models import Abonelik
        from datetime import date

        username = request.POST.get("username", "").strip()
        email    = request.POST.get("email", "").strip()
        sifre    = request.POST.get("sifre", "").strip()
        plan     = request.POST.get("plan", "demo")
        bitis    = request.POST.get("bitis", "")

        hata = None

        if not username or not sifre or not bitis:
            hata = "Kullanıcı adı, şifre ve bitiş tarihi zorunludur."
        elif User.objects.filter(username=username).exists():
            hata = f'"{username}" kullanıcı adı zaten kullanımda.'
        else:
            try:
                bitis_tarihi = date.fromisoformat(bitis)
            except ValueError:
                hata = "Geçersiz tarih formatı."

        if hata:
            kullanicilar = User.objects.filter(is_staff=False).prefetch_related('abonelik').order_by('username')
            from django.utils import timezone
            return render(request, "karsilastirma/abonelik_yonetim.html", {
                "kullanicilar": kullanicilar,
                "bugun":        timezone.localdate(),
                "form_hata":    hata,
                "form_data":    request.POST,
            })

        yeni = User.objects.create_user(username=username, email=email, password=sifre)
        Abonelik.objects.create(kullanici=yeni, plan=plan, bitis=bitis_tarihi, aktif=True)
        return redirect('abonelik_yonetim')


@method_decorator(staff_member_required(login_url='giris'), name='dispatch')
class OdemeEkleView(View):
    """Admin tarafından kullanıcıya ödeme kaydı ekler."""

    def post(self, request):
        from datetime import date
        kullanici_id = request.POST.get("kullanici_id")
        tutar        = request.POST.get("tutar", "").strip()
        tarih        = request.POST.get("tarih", "").strip()
        yontem       = request.POST.get("yontem", "havale")
        aciklama     = request.POST.get("aciklama", "").strip()

        kullanici = get_object_or_404(User, pk=kullanici_id, is_staff=False)

        try:
            tutar_dec   = float(tutar.replace(",", "."))
            tarih_obj   = date.fromisoformat(tarih)
        except (ValueError, TypeError):
            return redirect('abonelik_yonetim')

        Odeme.objects.create(
            kullanici = kullanici,
            tutar     = tutar_dec,
            tarih     = tarih_obj,
            yontem    = yontem,
            aciklama  = aciklama,
        )
        return redirect('abonelik_yonetim')


class OdemeGecmisiView(AbonelikGerekli, View):
    """Kullanıcının kendi ödeme geçmişini görür."""
    template_name = "karsilastirma/odeme_gecmisi.html"

    def get(self, request):
        odemeler = Odeme.objects.filter(kullanici=request.user).order_by("-tarih")
        toplam   = sum(o.tutar for o in odemeler)
        return render(request, self.template_name, {
            "odemeler": odemeler,
            "toplam":   toplam,
        })


class CikisView(View):
    def get(self, request):
        logout(request)
        return redirect('arama')  # Ana sayfa — modal otomatik açılacak


@method_decorator(login_required(login_url='/'), name='dispatch')
class IskontoYonetimView(View):
    """Her kullanıcı kendi iskonto bilgilerini AJAX ile kaydeder/listeler."""

    def get(self, request):
        iskontolar = list(
            ToptanciIskonto.objects.filter(kullanici=request.user)
            .values('toptanci_adi', 'iskonto_metni')
        )
        return JsonResponse({"iskontolar": iskontolar})

    def post(self, request):
        try:
            body = json.loads(request.body)
        except (ValueError, json.JSONDecodeError):
            return JsonResponse({"hata": "Geçersiz istek"}, status=400)

        toptanci_adi   = body.get("toptanci_adi", "").strip()
        iskonto_metni  = body.get("iskonto_metni", "").strip()

        if not toptanci_adi:
            return JsonResponse({"hata": "Toptancı adı zorunlu"}, status=400)

        obj, _ = ToptanciIskonto.objects.update_or_create(
            kullanici=request.user,
            toptanci_adi=toptanci_adi,
            defaults={"iskonto_metni": iskonto_metni},
        )
        return JsonResponse({"ok": True, "toptanci_adi": obj.toptanci_adi})


class UyelikTalepView(View):
    """Üyelik talep formunu işler, siteye mail gönderir."""

    def post(self, request):
        import json as _json
        from django.core.mail import send_mail
        from django.conf import settings as conf

        try:
            body = _json.loads(request.body)
        except (ValueError, _json.JSONDecodeError):
            return JsonResponse({"hata": "Geçersiz istek"}, status=400)

        ad_soyad = body.get("ad_soyad", "").strip()
        telefon  = body.get("telefon",  "").strip()
        email    = body.get("email",    "").strip()
        plan     = body.get("plan",     "").strip()
        mesaj    = body.get("mesaj",    "").strip()

        if not ad_soyad or not telefon:
            return JsonResponse({"hata": "Ad soyad ve telefon zorunludur"}, status=400)
        if not email:
            return JsonResponse({"hata": "E-posta zorunludur"}, status=400)

        plan_label = {
            "aylik":  "Aylık — 1.000 ₺/ay (KDV hariç)",
            "yillik": "Yıllık — 10.000 ₺/yıl (KDV hariç, 2 ay bedava)",
            "demo":   "Demo",
        }.get(plan, plan)

        konu = f"[MesBul] Yeni Üyelik Talebi — {ad_soyad} ({plan_label})"
        icerik = (
            f"Yeni üyelik talebi geldi:\n\n"
            f"Ad Soyad : {ad_soyad}\n"
            f"Telefon  : {telefon}\n"
            f"E-posta  : {email or '—'}\n"
            f"Plan     : {plan_label}\n"
            f"Mesaj    : {mesaj or '—'}\n"
        )

        alici = getattr(conf, 'ILETISIM_ALICI_EMAIL', '') or conf.EMAIL_HOST_USER
        try:
            from django.core.mail import EmailMessage
            msg = EmailMessage(
                subject=konu,
                body=icerik,
                from_email=conf.DEFAULT_FROM_EMAIL,
                to=[alici],
                reply_to=[email],   # "Yanıtla" tuşu müşteriye gider
            )
            msg.send(fail_silently=False)
        except Exception as e:
            print(f"[UyelikTalep] Mail gönderilemedi: {e}")
            return JsonResponse({"hata": "Mail gönderilemedi, lütfen tekrar deneyin."}, status=500)

        return JsonResponse({"ok": True})


@method_decorator(staff_member_required(login_url='giris'), name='dispatch')
class AbonelikYonetimView(View):
    """Sadece staff kullanıcılar erişebilir. Tüm kullanıcıları ve abonelik durumlarını listeler."""
    template_name = "karsilastirma/abonelik_yonetim.html"

    def get(self, request):
        from django.utils import timezone
        from datetime import timedelta
        from .models import Abonelik

        bugun = timezone.localdate()
        hafta_sonu = bugun + timedelta(days=7)

        kullanicilar = User.objects.filter(is_staff=False).prefetch_related('abonelik').order_by('username')

        aktif_sayisi = sum(1 for u in kullanicilar if hasattr(u, 'abonelik') and u.abonelik.erisim_var_mi)
        bu_hafta_biten = Abonelik.objects.filter(bitis__gte=bugun, bitis__lte=hafta_sonu, aktif=True).count()

        return render(request, self.template_name, {
            "kullanicilar":    kullanicilar,
            "bugun":           bugun,
            "aktif_sayisi":    aktif_sayisi,
            "bu_hafta_biten":  bu_hafta_biten,
        })


@method_decorator(staff_member_required(login_url='giris'), name='dispatch')
class AbonelikKaydetView(View):
    """Yeni abonelik ekle veya mevcut aboneliği güncelle."""

    def post(self, request, kullanici_id):
        from datetime import date
        from .models import Abonelik

        kullanici = get_object_or_404(User, pk=kullanici_id, is_staff=False)

        plan    = request.POST.get("plan", "demo")
        bitis   = request.POST.get("bitis", "")
        aktif   = request.POST.get("aktif") == "on"

        if not bitis:
            return redirect('abonelik_yonetim')

        try:
            bitis_tarihi = date.fromisoformat(bitis)
        except ValueError:
            return redirect('abonelik_yonetim')

        Abonelik.objects.update_or_create(
            kullanici=kullanici,
            defaults={
                "plan":   plan,
                "bitis":  bitis_tarihi,
                "aktif":  aktif,
            }
        )
        return redirect('abonelik_yonetim')


# ── Not Yönetimi ─────────────────────────────────────────────────────────────

class NotlarView(LoginRequiredMixin, View):
    """Kullanıcının notlarını JSON olarak döner (AJAX)."""
    login_url = '/'

    def get(self, request):
        # Süresi dolmuş notları sil
        Notlar.objects.filter(kullanici=request.user, silinme__lt=timezone.now()).delete()

        notlar = Notlar.objects.filter(kullanici=request.user)
        data = [
            {
                "id":         n.pk,
                "ebat":       n.ebat,
                "marka":      n.marka,
                "musteri":    n.musteri,
                "icerik":     n.icerik,
                "tarih":      n.olusturulma.strftime("%d.%m.%Y %H:%M"),
                "kalan_gun":  n.kalan_gun,
            }
            for n in notlar
        ]
        return JsonResponse({"notlar": data})


class NotEkleView(LoginRequiredMixin, View):
    """Yeni not ekle (AJAX POST)."""
    login_url = '/'

    def post(self, request):
        try:
            body  = json.loads(request.body)
        except (json.JSONDecodeError, ValueError):
            return JsonResponse({"hata": "Geçersiz istek"}, status=400)

        icerik  = body.get("icerik",   "").strip()
        ebat    = body.get("ebat",     "").strip()
        marka   = body.get("marka",    "").strip()
        musteri = body.get("musteri",  "").strip()

        if not icerik:
            return JsonResponse({"hata": "Not boş olamaz"}, status=400)

        # Süresi dolmuş notları temizle
        Notlar.objects.filter(kullanici=request.user, silinme__lt=timezone.now()).delete()

        not_obj = Notlar.objects.create(
            kullanici=request.user,
            ebat=ebat,
            marka=marka,
            musteri=musteri,
            icerik=icerik,
        )
        return JsonResponse({
            "id":         not_obj.pk,
            "ebat":       not_obj.ebat,
            "marka":      not_obj.marka,
            "musteri":    not_obj.musteri,
            "icerik":     not_obj.icerik,
            "tarih":      not_obj.olusturulma.strftime("%d.%m.%Y %H:%M"),
            "kalan_gun":  not_obj.kalan_gun,
        }, status=201)


class NotSilView(LoginRequiredMixin, View):
    """Notu sil (AJAX DELETE)."""
    login_url = '/'

    def delete(self, request, not_id):
        not_obj = get_object_or_404(Notlar, pk=not_id, kullanici=request.user)
        not_obj.delete()
        return JsonResponse({"ok": True})
