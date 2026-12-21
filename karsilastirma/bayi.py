from decimal import Decimal

from django import forms
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST, require_http_methods

from .kaynak import durumlar, kaynak_aktif
from .katalog_onbellek import yenileyiciler
from .models import TeklifAyari, ToptanciDurumu


def demo(user):
    return not user.is_staff and user.abonelik.plan == "demo"


class AyarFormu(forms.ModelForm):
    class Meta:
        model = TeklifAyari
        fields = ["firma", "telefon", "yuzde", "sabit", "montaj", "saat"]

    def clean(self):
        veri = super().clean()
        for alan in ("yuzde", "sabit", "montaj"):
            if veri.get(alan, 0) < Decimal(0):
                self.add_error(alan, "Negatif değer girmeyin.")
        if not 1 <= veri.get("saat", 0) <= 8760:
            self.add_error("saat", "1 ile 8760 saat arasında bir süre girin.")
        return veri


@login_required(login_url="/")
@require_POST
def teklif_ayari(request):
    if demo(request.user):
        return JsonResponse({"hata": "Demo hesabında kalıcı kayıt yapılamaz."}, status=403)
    form = AyarFormu(request.POST)
    if not form.is_valid():
        return JsonResponse({"hata": next(iter(form.errors.values()))[0]}, status=400)
    TeklifAyari.objects.update_or_create(kullanici=request.user, defaults=form.cleaned_data)
    return JsonResponse({"ok": True})


@staff_member_required(login_url="giris")
@require_http_methods(["GET", "POST"])
def kontrol(request):
    from .views import TOPTANCI_ARAMALARI

    if request.method == "POST":
        ad = request.POST.get("ad")
        islem = request.POST.get("islem")
        if ad not in TOPTANCI_ARAMALARI or islem not in ("ac", "kapat", "yenile"):
            return HttpResponseBadRequest()
        if islem == "yenile" or (ad == "Simetri" and islem == "ac"):
            ara = TOPTANCI_ARAMALARI[ad]
            try:
                if ad == "NetLastik":
                    ara("205/55R16")
                else:
                    yenileyiciler[ara.__module__]()
            except Exception:
                messages.error(request, f"{ad} bağlantısı kontrol edilemedi. Son başarılı veri korunuyor.")
            else:
                if islem == "ac":
                    ToptanciDurumu.objects.update_or_create(ad=ad, defaults={"aktif": True})
                    messages.success(request, f"{ad} kataloğu yenilendi ve aramaya açıldı.")
                    return redirect("kontrol")
                kayit, _ = ToptanciDurumu.objects.get_or_create(
                    ad=ad, defaults={"aktif": kaynak_aktif(ad, None)}
                )
                kayit.save(update_fields=["degisim"])
                messages.success(request, f"{ad} sorgusu tamamlandı.")
        else:
            ToptanciDurumu.objects.update_or_create(ad=ad, defaults={"aktif": islem == "ac"})
            messages.success(request, f"{ad} aramalara " + ("açıldı." if islem == "ac" else "kapatıldı."))
        return redirect("kontrol")

    ayarlar = ToptanciDurumu.objects.in_bulk()
    satirlar = []
    for ad, veri in durumlar(TOPTANCI_ARAMALARI).items():
        satirlar.append({"ad": ad, "aktif": kaynak_aktif(ad, ayarlar.get(ad)), **veri})
    return render(request, "karsilastirma/kontrol.html", {
        "satirlar": satirlar,
        "eposta": bool(settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD),
    })
