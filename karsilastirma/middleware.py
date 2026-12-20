"""
TekOturumMiddleware
───────────────────
Admin (is_staff) kullanıcılar hariç, her kullanıcının yalnızca
bir aktif oturumu olabilir.

Nasıl çalışır:
  - Giriş sırasında (GirisView.post) abonelik kaydına güncel
    session_key yazılır, eski session silinir.
  - Bu middleware her istekte:
      1. Kullanıcı giriş yapmış mı?
      2. Staff değil mi?
      3. Aboneliği var mı?
      4. Mevcut session_key, kayıtlı key ile eşleşiyor mu?
    Eşleşmiyorsa oturumu sonlandırıp giriş sayfasına yönlendirir.
"""

from datetime import timedelta

from django.contrib.auth import logout
from django.shortcuts import redirect, render
from django.utils import timezone

from .models import Abonelik


OTURUM_SURESI = timedelta(hours=12)


def abonelik_engeli(request, kullanici):
    abonelik = getattr(kullanici, "abonelik", None)
    if abonelik and abonelik.erisim_var_mi:
        return None
    if abonelik and abonelik.aktif:
        Abonelik.objects.filter(pk=abonelik.pk, bitis__lt=timezone.localdate()).update(aktif=False)
    if request.user.is_authenticated:
        logout(request)
    return render(request, "karsilastirma/abonelik_bitti.html", {
        "bitis": abonelik.bitis if abonelik else None,
        "pasif": abonelik and not abonelik.suresi_doldu_mu(),
    }, status=403)


class TekOturumMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            request.user.is_authenticated
            and not request.user.is_staff
        ):
            # Önceden açılmış oturumları da son girişten itibaren sınırla.
            if request.user.last_login:
                bitis = request.user.last_login + OTURUM_SURESI
                if bitis <= timezone.now():
                    logout(request)
                    return redirect("arama")
                if request.session.get_expiry_date() > bitis:
                    request.session.set_expiry(bitis)

            engel = abonelik_engeli(request, request.user)
            if engel is not None:
                return engel

            abonelik = request.user.abonelik
            if abonelik.plan not in ("demo", "deneme"):
                if abonelik.session_key and abonelik.session_key != request.session.session_key:
                    logout(request)
                    return redirect("/?login_hata=oturum&u=")

        return self.get_response(request)
