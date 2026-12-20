from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import Abonelik


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class OturumTestleri(TestCase):
    def setUp(self):
        self.an = timezone.now().replace(microsecond=0)
        self.bayi = User.objects.create_user("bayi", password="test")
        Abonelik.objects.create(
            kullanici=self.bayi, plan="aylik", bitis=timezone.localdate() + timedelta(days=5)
        )

    def test_oturum_kullanildikca_uzamaz(self):
        with patch("django.utils.timezone.now", return_value=self.an):
            self.client.post("/giris/", {"kullanici_adi": "bayi", "sifre": "test"})
            self.assertEqual(self.client.session.get_expiry_age(), 43200)
        with patch("django.utils.timezone.now", return_value=self.an + timedelta(hours=11)):
            self.assertTrue(self.client.get("/").wsgi_request.user.is_authenticated)
            self.assertEqual(self.client.session.get_expiry_age(), 3600)
        with patch("django.utils.timezone.now", return_value=self.an + timedelta(hours=12)):
            self.assertFalse(self.client.get("/").wsgi_request.user.is_authenticated)

    def test_onceki_oturumun_suresi_son_giristen_hesaplanir(self):
        with patch("django.utils.timezone.now", return_value=self.an):
            self.client.force_login(self.bayi)
        with patch("django.utils.timezone.now", return_value=self.an + timedelta(hours=13)):
            self.assertRedirects(self.client.get("/"), "/", fetch_redirect_response=False)
            self.assertNotIn("_auth_user_id", self.client.session)

    def test_admin_varsayilan_sureyi_kullanir(self):
        User.objects.create_user("yonetici", password="test", is_staff=True)
        self.client.post("/giris/", {"kullanici_adi": "yonetici", "sifre": "test"})
        self.assertEqual(self.client.session.get_expiry_age(), settings.SESSION_COOKIE_AGE)

    def test_suresi_dolmus_abonelik_oturum_acamaz(self):
        Abonelik.objects.update(bitis=timezone.localdate() - timedelta(days=1))
        response = self.client.post("/giris/", {"kullanici_adi": "bayi", "sifre": "test"})
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.bayi.refresh_from_db()
        self.assertIsNone(self.bayi.last_login)
        self.assertFalse(Abonelik.objects.get(kullanici=self.bayi).aktif)

    def test_geri_sayim_ve_acik_oturumun_kapanmasi(self):
        self.client.force_login(self.bayi)
        self.assertNotContains(self.client.get("/"), 'class="abonelik-uyari"')
        for gun in (3, 2, 1, 0):
            Abonelik.objects.update(bitis=timezone.localdate() + timedelta(days=gun))
            mesaj = f"{gun} gün kaldı" if gun else "Bugün aboneliğinizin son günü"
            self.assertContains(self.client.get("/"), mesaj)
        Abonelik.objects.update(bitis=timezone.localdate() - timedelta(days=1))
        self.assertEqual(self.client.get("/notlar/").status_code, 403)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_panel_suresi_gecen_aboneligi_kapatir(self):
        Abonelik.objects.update(bitis=timezone.localdate() - timedelta(days=1))
        self.client.force_login(User.objects.create_user("admin", is_staff=True))
        self.assertContains(self.client.get("/abonelikler/"), "Kapalı")
        self.assertFalse(Abonelik.objects.get(kullanici=self.bayi).aktif)
