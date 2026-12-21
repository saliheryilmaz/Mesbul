from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache, caches
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from . import uspa_servis, views
from .ebat import ebat_eslesir, standart_ebat
from .kaynak import durumlar
from .degerler import fiyat_oku, stok_oku
from .katalog_onbellek import yenileyiciler
from .models import Abonelik, AramaGecmisi, Notlar, TeklifAyari, ToptanciDurumu, ToptanciIskonto
from .takim import desen
from .sozluk import run_flat_mi


def lastik(ad="Pilot Sport 5", fiyat=1500, stok=4, yil="2026"):
    return uspa_servis.LastikUrun("USPA Lastik", "1", "Michelin", ad, fiyat, stok, yil, "Yaz")


@override_settings(CACHES={
    name: {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "bayi-" + name}
    for name in ("default", "arama_sonuclari")
}, EMAIL_HOST_USER="fixture", EMAIL_HOST_PASSWORD="fixture",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class BayiTestleri(TestCase):
    def setUp(self):
        cache.clear()
        caches["arama_sonuclari"].clear()
        self.admin = get_user_model().objects.create_user("yonetici", is_staff=True)
        self.user = get_user_model().objects.create_user("test")
        self.abone = Abonelik.objects.create(kullanici=self.user, plan="aylik", bitis=timezone.localdate())
        self.client.force_login(self.user)

    def test_run_flat_urun_kodlari(self):
        for kod in ["RFT", "R-F", "R.F.T.", "SSR*", "(ZP)", "ZPS", "ROF", "HRS",
                    "DSST", "EMT", "XRP", "TRF", "MOE", "RSC", "RunOnFlat", "Run-Flat",
                    "DriveGuard", "Zero Pressure", "P-RFT", "Hankook K127B", "Nokian FRT"]:
            with self.subTest(kod=kod):
                self.assertTrue(run_flat_mi("225/40R19 " + kod))
        self.assertTrue(run_flat_mi("Ventus K117B", "Hankook"))
        self.assertTrue(run_flat_mi("225/40RF19 93Y XL"))
        self.assertTrue(ebat_eslesir("225/40R19", "225/40RF19 93Y XL"))
        for ad in ["XL RF", "NRFTGEN", "PORSCHE", "ContiSeal", "MO", "Hankook RF11",
                   "Non-RFT", "Run Flat: Hayır", "RFT değil", "K127B", "FRT", ""]:
            with self.subTest(ad=ad):
                self.assertFalse(run_flat_mi(ad))

    def test_ebat_sinirlari(self):
        for boy in ["2055516", "205/55/16", "205 55 16", "205/55 ZR16", "205-55-16"]:
            self.assertEqual(standart_ebat(boy), "205/55R16")
            self.assertTrue(ebat_eslesir("205/55R16", "Model " + boy + " 91V"))
        for yanlis in ["1205/55R16", "205/55R160", "205/55R16.5", "205/55R16C", "205/50R16"]:
            self.assertFalse(ebat_eslesir("205/55R16", yanlis))
        self.assertTrue(ebat_eslesir("205/55R16C", "205/55/16C 98V"))

    @patch("karsilastirma.views._tum_toptancilarda_ara")
    def test_marka_secimi_yazim_farklarini_birlestirir_teklifleri_korur(self, ara):
        adlar = ["Contınental", "CONTINENTAL", "CONTİNENTAL", "Continental", "CONTI",
                 "Continenta", "Conti\u0307nenta", " Conti\u200bnental "]
        urunler = [lastik() for _ in adlar]
        for urun, ad in zip(urunler, adlar):
            urun.marka = ad
        ara.return_value = (urunler + [lastik()], [])
        yanit = self.client.post("/sonuclar/", {"ebat": "2055516"})
        self.assertEqual(yanit.context["marka_listesi"], ["Continental", "Michelin"])
        self.assertContains(yanit, 'data-filter="marka" data-value="Continental"', count=1)
        self.assertContains(yanit, 'data-marka="Continental"', count=2 * len(adlar))
        self.assertEqual(yanit.context["sonuc_sayisi"], len(adlar) + 1)
        secili = self.client.post("/sonuclar/", {"ebat": "2055516", "marka": "CONTİNENTAL"})
        self.assertEqual(secili.context["sonuc_sayisi"], len(adlar))
        self.assertEqual([u.marka for u in urunler], adlar)

    def test_katalog_marka_yazimlari(self):
        for ad, beklenen in [("Mıchelın", "Michelin"), ("MICHELIN-OTOMOBİL", "Michelin"),
                             ("Unıroyal", "Uniroyal"), ("BFGOODRICH", "BFGoodrich"),
                             ("DİĞER", "Diğer"), ("195/55R16", ""), ("Continental Plus", "Continental Plus")]:
            with self.subTest(ad=ad):
                self.assertEqual(views._normalize_marka(ad), beklenen)

    @patch("karsilastirma.views._tum_toptancilarda_ara")
    def test_fiyat_stok_dot(self, ara):
        ara.return_value = ([lastik(fiyat=x) for x in [0, -5, float("nan"), float("inf")]] +
                            [lastik("eski", yil="2022"), lastik("belirsiz", yil=""),
                             lastik("yok", 100, 0), lastik("iki", 300, 2), lastik("dort")], [])
        r = self.client.post("/sonuclar/", {"ebat": "2055516", "adet": "4", "min_dot": "2024"})
        ara.assert_called_once_with("205/55R16")
        self.assertEqual(r.context["sonuc_sayisi"], 1)
        self.assertEqual(r.context["en_ucuz_fiyat"], 1500)
        self.assertEqual([u.urun_adi for u in r.context["sonuclar"]], ["yok", "iki", "dort"])
        self.assertNotContains(r, 'data-ekle="0"')

    @patch("karsilastirma.views._meslas_stok", return_value=([], False))
    @patch("karsilastirma.views._tum_toptancilarda_ara")
    def test_demo_iki_oturum(self, ara, stok):
        self.abone.plan = "demo"
        self.abone.meslas_stok = True
        self.abone.save()
        diger = Client()
        diger.force_login(self.user)
        kaynak = lastik("USPA Lastik 205/55R16 Pilot Sport 5")
        ara.return_value = ([kaynak], ["Oltay"])
        self.assertNotContains(self.client.get("/"), "USPA Lastik")
        r = self.client.post("/sonuclar/", {"ebat": "2055516"})
        for isim in ("USPA Lastik", "Oltay", "b2b.uspa"):
            self.assertNotContains(r, isim)
        self.assertEqual(kaynak.toptanci, "USPA Lastik")
        self.assertEqual(kaynak.urun_adi, "USPA Lastik 205/55R16 Pilot Sport 5")
        stok.assert_not_called()
        ad = r.context["sonuclar"][0].toptanci
        self.assertEqual(self.client.post("/notlar/ekle/", {"icerik":"özel"}, content_type="application/json").status_code, 201)
        self.assertEqual(self.client.post("/iskonto/", {"toptanci_adi":ad,"iskonto_metni":"Nakit:%6"},
                                          content_type="application/json").status_code, 200)
        self.assertTrue(self.client.get("/notlar/").json()["notlar"])
        self.assertTrue(self.client.get("/iskonto/").json()["iskontolar"])
        self.assertFalse(diger.get("/notlar/").json()["notlar"])
        self.assertFalse(diger.get("/iskonto/").json()["iskontolar"])
        self.assertFalse(diger.get("/").context["gecmis"])
        self.assertEqual(self.client.post("/teklif-ayari/", {}).status_code, 403)
        self.assertEqual(self.client.get("/temsilci/").json()["temsilciler"], [])
        for model in (AramaGecmisi, Notlar, ToptanciIskonto):
            self.assertFalse(model.objects.exists())

    @patch("karsilastirma.views._meslas_stok", return_value=([], False))
    @patch("karsilastirma.views._tum_toptancilarda_ara", return_value=([lastik()], []))
    def test_firma_izni_ve_teklif_ayarlari(self, ara, stok):
        veri = dict(firma="Firma A", telefon="555", yuzde="10.50", sabit=10, montaj=500, saat=24)
        self.assertEqual(self.client.post("/teklif-ayari/", veri).status_code, 200)
        self.assertEqual(self.client.post("/teklif-ayari/", dict(veri, sabit=-1)).status_code, 400)
        self.assertEqual(TeklifAyari.objects.get().sabit, 10)
        r = self.client.post("/sonuclar/", {"ebat":"2055516"})
        self.assertEqual(r.context["teklif_ayari"]["firma"], "Firma A")
        stok.assert_not_called()
        self.client.force_login(self.admin)
        self.assertNotContains(self.client.post("/sonuclar/", {"ebat":"2055516"}), "Firma A")
        self.client.post(f"/abonelikler/{self.user.pk}/kaydet/", {
            "plan":"aylik", "bitis":timezone.localdate().isoformat(), "aktif":"on", "meslas_stok":"on"})
        self.client.force_login(self.user)
        self.client.post("/sonuclar/", {"ebat":"2055516"})
        self.assertEqual(stok.call_count, 2)

    @patch("karsilastirma.simetri_servis._xml_indir")
    def test_simetri_acmadan_once_katalog_dogrulanir(self, indir):
        self.client.force_login(self.admin)
        veri = {"ad": "Simetri", "islem": "ac"}
        with patch.dict(views.TOPTANCI_ARAMALARI, {"Simetri": views.simetri_ara}, clear=True):
            self.assertContains(self.client.get("/toptancilar/"), "Test et ve aramaya aç")
            indir.return_value = b"<error/>"
            self.client.post("/toptancilar/", veri)
            self.assertEqual(views._tum_toptancilarda_ara("2055516"), ([], []))
            indir.return_value = b"""<products xmlns="http://tempuri.org/"><product>
                <name>205 55 R16 91V</name><brand>Continental</brand>
                <price>4200</price><quantity>4</quantity></product></products>"""
            self.client.post("/toptancilar/", dict(veri, islem="yenile"))
            self.assertNotIn("Simetri", views.acik_kaynaklar(views.TOPTANCI_ARAMALARI))
            self.client.post("/toptancilar/", veri)
            urunler, hatalar = views._tum_toptancilarda_ara("2055516")
            self.assertEqual([u.toptanci for u in urunler], ["Simetri"])
            self.assertFalse(hatalar)
            self.client.post("/toptancilar/", dict(veri, islem="kapat"))
            self.assertEqual(views._tum_toptancilarda_ara("2055516"), ([], []))
            self.assertEqual(indir.call_count, 3)

    def test_kontrol_merkezi_ve_aktif_kaynaklar(self):
        self.assertEqual(self.client.post("/toptancilar/", {"ad":"Oltay","islem":"kapat"}).status_code, 302)
        self.assertFalse(ToptanciDurumu.objects.exists())
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/toptancilar/"), "USPA Lastik")
        for ad, ara in views.TOPTANCI_ARAMALARI.items():
            if ad != "NetLastik":
                self.assertIn(ara.__module__, yenileyiciler)
        ara = Mock(return_value=[lastik()])
        with patch.dict(views.TOPTANCI_ARAMALARI, {"USPA Lastik":ara}, clear=True):
            self.assertTrue(views._tum_toptancilarda_ara("2055516")[0])
            for islem in ["kapat", "ac"]:
                self.client.post("/toptancilar/", {"ad":"USPA Lastik","islem":islem})
                self.assertEqual(bool(views._tum_toptancilarda_ara("2055516")[0]), islem == "ac")
            self.assertEqual(ara.call_count, 2)

    @patch("karsilastirma.uspa_servis.tedarikci_ayari", return_value="fixture")
    @patch("karsilastirma.uspa_servis.requests.get")
    def test_yenileme_bos_xml_ve_uyari(self, get, ayar):
        self.client.force_login(self.admin)
        get.return_value.content = b"<Katalog><Urun><UrunAdi>2055516 X</UrunAdi></Urun></Katalog>"
        data = {"ad":"USPA Lastik","islem":"yenile"}
        self.client.post("/toptancilar/", data)
        bilgiler = durumlar(views.TOPTANCI_ARAMALARI)["USPA Lastik"]
        self.assertEqual([bilgiler[k] for k in ["adet", "fiyat", "dot", "mevsim", "stoksuz"]], [1]*5)
        get.return_value.content = b"<Katalog/>"
        for _ in range(2):
            self.client.post("/toptancilar/", data)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(get.call_count, 3)
        self.assertEqual(len(cache.get(uspa_servis.CACHE_KEY_STALE)), 1)
        self.assertEqual(durumlar(views.TOPTANCI_ARAMALARI)["USPA Lastik"]["zaman"], bilgiler["zaman"])

    @patch("karsilastirma.views._tum_toptancilarda_ara")
    def test_on_arka_sekmeleri_ve_ayni_ebat(self, ara):
        on = lastik("225/45R18 95V XL Pilot Sport 5")
        arka = lastik("255/40R18 99Y XL Pilot Sport 5")
        self.assertNotEqual(desen(on), desen(lastik(arka.urun_adi+" AO")))
        ara.side_effect = [([on],[]), ([arka, lastik(arka.urun_adi, stok=1)],[]), ([on],[])]
        r = self.client.post("/sonuclar/", {"ebat":"2254518", "arka":"2554018"})
        self.assertEqual([u.boy for u in r.context["sonuclar"]], ["225/45R18", "255/40R18", "255/40R18"])
        self.assertEqual([(t["aks"],t["sayi"]) for t in r.context["sekmeler"]], [("Ön",1),("Arka",1)])
        self.assertContains(r, 'role="tab"', count=2)
        self.assertNotContains(r, "Takım seçenekleri")
        self.assertNotContains(r, 'data-grup=')
        self.assertEqual(r.context["adet"],"2")
        r = self.client.post("/sonuclar/", {"ebat":"2254518", "arka":"225/45R18"})
        self.assertEqual(r.context["adet"],"4")
        self.assertNotContains(r, 'role="tab"')
        self.assertEqual(ara.call_count, 3)

    @patch("karsilastirma.views._meslas_stok")
    @patch("karsilastirma.views._tum_toptancilarda_ara")
    def test_sekmelerde_bos_sonuc_stok_ve_hatalar(self, ara, stok):
        self.client.force_login(self.admin)
        ara.side_effect = [([], ["Oltay"]), ([lastik("255/35R19 Pilot Sport 5")], [])]
        stok.side_effect = [([{"model": "Ön model", "adet": 3}], False), ([], True)]
        r = self.client.post("/sonuclar/", {"ebat": "225/40R19", "arka": "255/35R19"})
        on, arka = r.context["sekmeler"]
        self.assertEqual((on["sayi"], arka["sayi"]), (0, 1))
        self.assertEqual((on["hatalar"], arka["hatalar"]), (["Oltay"], []))
        self.assertEqual((len(on["stok"]), arka["stok_hatasi"]), (1, True))
        self.assertEqual(r.context["sonuc_sayisi"], 0)
        self.assertIsNone(r.context["en_ucuz_fiyat"])
        self.assertContains(r, 'data-ebat-bilgi="255/35R19" hidden')
        self.assertContains(r, 'role="tab"', count=2)

    def test_katalog_sayilari(self):
        for raw in ("5.750,25", "5750.25", "5,750.25", "5750,25"):
            self.assertEqual(fiyat_oku(raw), 5750.25)
        self.assertEqual(fiyat_oku("8.611", binlik=True), 8611)
        self.assertEqual(fiyat_oku("5750.000", binlik=True), 5750)
        self.assertEqual(stok_oku("20+"), 20)
        self.assertEqual(stok_oku("4,00"), 4)
        self.assertEqual(stok_oku("-5"), 0)
        with self.assertRaises(ValueError):
            fiyat_oku("nan")

    @patch("karsilastirma.views._tum_toptancilarda_ara")
    def test_eksik_ebat_ile_katalog_taranmaz(self, ara):
        for deger in ({"ebat":"205"}, {"ebat":"2055516", "arka":"25"}):
            self.assertContains(self.client.post("/sonuclar/", deger, follow=True), "Lastik ebadını kontrol edin")
        ara.assert_not_called()


@override_settings(DEBUG=False)
class TeklifDosyaTestleri(TestCase):
    def test_teklif_dosyalari_django_uzerinden_yuklenir(self):
        from django.templatetags.static import static
        for uzanti, tip in (("js", "javascript"), ("css", "text/css")):
            with self.subTest(uzanti=uzanti):
                yanit = self.client.get(static("karsilastirma/teklif." + uzanti))
                try:
                    self.assertEqual(yanit.status_code, 200)
                    self.assertIn(tip, yanit.headers["Content-Type"])
                    self.assertGreater(int(yanit.headers["Content-Length"]), 0)
                finally:
                    yanit.close()
