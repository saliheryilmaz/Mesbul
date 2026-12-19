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
