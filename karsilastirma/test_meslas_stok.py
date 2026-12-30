from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase


@patch.dict("os.environ", MESBUL_STOK_TOKEN="fixture", MESBUL_YEREL_STOK="0")
@patch("karsilastirma.views._tum_toptancilarda_ara", return_value=([], []))
@patch("karsilastirma.views.requests.get")
class MeslasStokTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user("stokadmin", is_staff=True))

    def test_meslas_nakit_fiyati(self, get, ara):
        get.return_value.status_code = 200
        get.return_value.json.return_value = {"urunler": [{
            "model": "185/65R15 Winter", "kod": "0355458", "marka": "Continental",
            "adet": "2.0000", "satis_fiyati": "4900.0000", "mevsim": "Kış", "dot": "2026",
        }]}
        r = self.client.post("/sonuclar/", {"ebat": "1856515", "adet": "2"})
        get.assert_called_once_with("https://meslas.mesdia.com.tr/mesbul/api/stok/",
            headers={"Authorization": "Bearer fixture"},
            params={"ebat": "185/65R15", "marka": "", "mevsim": "", "min_dot": ""},
            timeout=(2, 4), allow_redirects=False)
        for text in ("Meslas Otomotiv", "0355458", "2 adet", "4.900,00 ₺"):
            self.assertContains(r, text)
        self.assertNotContains(r, "Bearer fixture")
        r = self.client.post("/sonuclar/", {"ebat": "1856515", "adet": "4"})
        self.assertNotContains(r, "0355458")

    def test_yonlendirmede_anahtar_iletilmez(self, get, ara):
        get.return_value.status_code = 302
        r = self.client.post("/sonuclar/", {"ebat": "2055516"})
        self.assertContains(r, "stok bilgisi şu anda alınamadı")
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        get.return_value.json.assert_not_called()
