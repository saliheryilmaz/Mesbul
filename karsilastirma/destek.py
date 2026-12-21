import logging
import re
from urllib.parse import urlencode

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods
from django.core.cache import cache
from django.core.mail import EmailMessage, get_connection
from django.core.validators import validate_email
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .models import DestekTalebi

logger = logging.getLogger(__name__)


class DestekFormu(forms.ModelForm):
    class Meta:
        model = DestekTalebi
        fields = ["iletisim", "mesaj"]

    def clean_iletisim(self):
        bilgi = self.cleaned_data["iletisim"]
        if "@" in bilgi:
            validate_email(bilgi)
        elif not re.fullmatch(r"\+?[0-9]{10,15}", re.sub(r"[ ()-]", "", bilgi)):
            raise forms.ValidationError("Geçerli bir telefon numarası veya e-posta girin.")
        return bilgi


def bildirim_gonder(talep):
    alici = settings.DESTEK_ALICI_EMAIL
    if settings.EMAIL_BACKEND.endswith("smtp.EmailBackend") and not (settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD):
        return
    try:
        EmailMessage(
            subject=f"[MesBul] Teknik destek #{talep.pk}",
            body=f"İletişim: {talep.iletisim}\n\n{talep.mesaj}",
            to=[alici],
            reply_to=[talep.iletisim] if "@" in talep.iletisim else [],
            connection=get_connection(timeout=5),
        ).send()
    except Exception:
        logger.warning("Destek bildirimi gönderilemedi. Talep #%s", talep.pk)


@require_POST
def teknik_destek(request):
    form = DestekFormu(request.POST)
    if not form.is_valid():
        return JsonResponse({"hata": next(iter(form.errors.values()))[0]}, status=400)

    kimlik = request.user.pk if request.user.is_authenticated else request.META.get("REMOTE_ADDR")
    anahtar = f"destek:{kimlik}"
    if not cache.add(anahtar, True, 30):
        return JsonResponse({"hata": "Yeni bir talep için 30 saniye bekleyin."}, status=429)

    talep = form.save(commit=False)
    if request.user.is_authenticated and not ortak_demo(request.user):
        talep.kullanici = request.user
    talep.save()
    bildirim_gonder(talep)
    return JsonResponse({"numara": talep.pk}, status=201)


def ortak_demo(user):
    return not user.is_staff and getattr(user, "abonelik", None) and user.abonelik.plan == "demo"


class YanitFormu(forms.ModelForm):
    class Meta:
        model = DestekTalebi
        fields = ["durum", "yanit"]


@login_required(login_url="/")
@require_http_methods(["GET", "POST"])
def destek_merkezi(request):
    yonetici = request.user.is_staff
    if ortak_demo(request.user):
        return redirect("arama")

    if request.method == "POST":
        if not yonetici:
            return JsonResponse({"hata": "Yetkiniz yok."}, status=403)
        try:
            numara = int(request.POST.get("numara", ""))
        except ValueError:
            return JsonResponse({"hata": "Geçersiz talep numarası."}, status=400)
        talep = get_object_or_404(DestekTalebi, pk=numara)
        form = YanitFormu(request.POST, instance=talep)
        if not form.is_valid():
            return JsonResponse({"hata": "Yanıtı ve durumu kontrol edin."}, status=400)
        if not talep.kullanici_id and form.cleaned_data["yanit"]:
            return JsonResponse({"hata": "Ziyaretçiye doğrudan ulaşın."}, status=400)
        talep.save(update_fields=["durum", "yanit"])
        messages.success(request, f"#{talep.pk} numaralı talep güncellendi.")
        return redirect("destek_merkezi")

    talepler = DestekTalebi.objects.select_related("kullanici")
    if not yonetici:
        talepler = talepler.filter(kullanici=request.user)
    durum = request.GET.get("durum", "")
    if durum in DestekTalebi.Durum.values:
        talepler = talepler.filter(durum=durum)
    else:
        durum = ""
    return render(request, "karsilastirma/destek.html", {
        "sayfa": Paginator(talepler, 15).get_page(request.GET.get("sayfa")),
        "durum": durum,
        "durumlar": DestekTalebi.Durum.choices,
        "yonetici": yonetici,
    })


def destek_bilgileri(request):
    bilgiler = {"destek_email": settings.DESTEK_ALICI_EMAIL}
    numara = re.sub(r"[\s()-]", "", settings.DESTEK_WHATSAPP)
    eslesme = re.fullmatch(r"(?:\+?90|0)?([2-5][0-9]{9})", numara)
    if eslesme:
        mesaj = urlencode({"text": "Merhaba, MesBul için teknik destek almak istiyorum."})
        bilgiler["destek_whatsapp"] = f"https://wa.me/90{eslesme[1]}?{mesaj}"
    return bilgiler
