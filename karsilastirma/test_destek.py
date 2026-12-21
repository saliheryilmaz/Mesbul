from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings

from django.contrib.auth.models import User
from django.utils import timezone

from .models import Abonelik, DestekTalebi


@override_settings(
    DESTEK_ALICI_EMAIL="destek@example.com",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "destek"}},
)
class DestekTestleri(TestCase):
    def setUp(self):
        cache.clear()
        self.veri = {"iletisim": "bayi@example.org", "mesaj": "Giriş yapamıyorum."}

    def test_whatsapp_destek_baglantisi(self):
        for numara in ("+90 (555) 000-00-00", "05550000000", "905550000000"):
            with self.subTest(numara=numara), self.settings(DESTEK_WHATSAPP=numara):
                yanit = self.client.get("/")
                self.assertContains(yanit, 'href="https://wa.me/905550000000?text=Merhaba')
                self.assertContains(yanit, "Talep gönder")

    def test_whatsapp_numarasi_yoksa_veya_gecersizse_baglanti_gizlenir(self):
        for numara in ("", "123", "905550000000?text=test"):
            with self.subTest(numara=numara), self.settings(DESTEK_WHATSAPP=numara):
                yanit = self.client.get("/")
                self.assertNotContains(yanit, "wa.me/")
                self.assertContains(yanit, "Talep gönder")

    @override_settings(DESTEK_WHATSAPP="05550000000")
    def test_musteri_destek_merkezinden_whatsappa_ulasir(self):
        user = User.objects.create_user("musteri", email="musteri@example.org")
        Abonelik.objects.create(kullanici=user, plan="aylik", bitis=timezone.localdate())
        self.client.force_login(user)
        yanit = self.client.get("/destek/")
        self.assertContains(yanit, "https://wa.me/905550000000?", count=2)
        self.assertNotIn(user.email, yanit.context["destek_whatsapp"])

    def test_ziyaretci_talebi_ve_tekrar_gonderim(self):
        self.assertContains(self.client.get("/"), "Teknik destek")
        response = self.client.post("/teknik-destek/", self.veri)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["numara"], DestekTalebi.objects.get().pk)
        self.assertEqual(mail.outbox[0].to, ["destek@example.com"])
        self.assertEqual(mail.outbox[0].reply_to, ["bayi@example.org"])
        self.assertEqual(self.client.post("/teknik-destek/", self.veri).status_code, 429)
        self.assertEqual(DestekTalebi.objects.count(), 1)

    @patch("karsilastirma.destek.EmailMessage.send", side_effect=OSError)
    def test_eposta_hatasinda_kayit_korunur(self, send):
        self.veri["iletisim"] = "0555 000 00 00"
        self.assertEqual(self.client.post("/teknik-destek/", self.veri).status_code, 201)
        self.assertTrue(DestekTalebi.objects.filter(durum="yeni").exists())

    def test_gecersiz_iletisim(self):
        self.veri["iletisim"] = "123"
        self.assertEqual(self.client.post("/teknik-destek/", self.veri).status_code, 400)
        self.assertFalse(DestekTalebi.objects.exists())

    def test_destek_merkezi_yanit_ve_gizlilik(self):
        sahip = User.objects.create_user("sahip")
        diger = User.objects.create_user("diger")
        for kisi in (sahip, diger):
            Abonelik.objects.create(kullanici=kisi, plan="aylik", bitis=timezone.localdate())
        self.client.force_login(sahip)
        numara = self.client.post("/teknik-destek/", self.veri).json()["numara"]
        veri = {"numara": numara, "yanit": "Kontrol ettik", "durum": "cozuldu"}
        self.client.force_login(diger)
        self.assertNotContains(self.client.get("/destek/"), self.veri["mesaj"])
        self.assertEqual(self.client.post("/destek/", veri).status_code, 403)
        self.client.force_login(User.objects.create_user("admin", is_staff=True))
        self.assertContains(self.client.get("/destek/?durum=yeni"), self.veri["mesaj"])
        self.assertRedirects(self.client.post("/destek/", veri), "/destek/")
        self.client.force_login(sahip)
        self.assertContains(self.client.get("/destek/?durum=cozuldu"), "Kontrol ettik")
