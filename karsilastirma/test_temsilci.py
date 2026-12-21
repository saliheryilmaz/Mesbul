from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .models import Abonelik, ToptanciTemsilci
from .uspa_servis import LastikUrun


class TemsilciTestleri(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(username="yonetici", is_staff=True)
        self.bayi = get_user_model().objects.create_user(username="bayi")
        Abonelik.objects.create(kullanici=self.bayi, plan="aylik", bitis=timezone.localdate())
        self.veri = {"toptanci_adi": "Oltay", "ad_soyad": "Test", "telefon": "0555"}

    def test_ortak_rehber_ve_kisisel_iskonto(self):
        ToptanciTemsilci.objects.create(kullanici=self.bayi, toptanci_adi="Oltay", not_bilgisi="özel")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/"), 'id="tem-form"')
        for ad in ["İlk", "Son"]:
            self.veri["ad_soyad"] = ad
            self.assertEqual(self.client.post("/temsilci/", self.veri, content_type="application/json").status_code, 200)
        self.assertEqual(ToptanciTemsilci.objects.filter(ortak=True).count(), 1)
        self.client.post("/iskonto/", {"toptanci_adi": "Oltay", "iskonto_metni": "Nakit:%5"},
                         content_type="application/json")
        self.client.force_login(self.bayi)
        self.assertEqual(self.client.post("/temsilci/", {}, content_type="application/json").status_code, 403)
        self.assertEqual(self.client.get("/temsilci/").json()["temsilciler"], [dict(self.veri, not_bilgisi="")])
        self.assertEqual(self.client.get("/iskonto/").json()["iskontolar"], [])
        self.assertNotContains(self.client.get("/"), 'id="tem-form"')
        urun = LastikUrun("Oltay", "1", "Test", "Primacy", 1800, 4, "2026", "Yaz")
        with patch("karsilastirma.views._tum_toptancilarda_ara", return_value=([urun], [])):
            sayfa = self.client.post("/sonuclar/", {"ebat": "205/55R16"})
        self.assertContains(sayfa, 'data-temsilci="Oltay"', count=2)
        self.assertNotContains(sayfa, 'id="tem-form"')
