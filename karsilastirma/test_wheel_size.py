from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse


@override_settings(WHEEL_SIZE_API_KEY="fixture-key", CACHES={
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "wheel-tests"},
})
class AracEbatTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("arac_ebat")
        self.user = get_user_model().objects.create_user("katalog")
        self.client.force_login(self.user)

    @patch("karsilastirma.wheel_size.requests.get")
    def test_membership_required_before_provider_call(self, get):
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)
        get.assert_not_called()

    @patch("karsilastirma.wheel_size.requests.get")
    def test_axles_and_cache(self, get):
        self.user.is_staff = True
        self.user.save()
        filters = {"make": "bmw", "model": "3-series", "year": "2020", "modification": "320i"}
        rows = [[{"slug": value, "name": value}] for value in filters.values()]
        rows.append([{"wheels": [{"is_stock": True, "front": {"tire": "225/45R18"},
                                  "rear": {"tire": "255/40R18"}}]}])
        get.side_effect = [Mock(status_code=200, **{"json.return_value": {"data": items}}) for items in rows]
        self.assertContains(self.client.get(reverse("arama")), "Araca göre ebat bul")
        get.assert_not_called()
        for _ in range(2):
            response = self.client.get(self.url, filters)
            self.assertContains(response, 'data-size="225/45R18"')
            self.assertContains(response, 'data-size="255/40R18"')
            self.assertContains(response, "Orijinal ekipman")
            self.assertContains(response, 'data-team="225/45R18" data-rear="255/40R18"')
            self.assertNotContains(response, "fixture-key")
        self.assertEqual(get.call_count, 5)
        self.assertEqual(get.call_args.kwargs["params"], dict(filters, region="eudm", user_key="fixture-key"))

    @override_settings(WHEEL_SIZE_API_KEY="")
    @patch("karsilastirma.wheel_size.requests.get")
    def test_missing_key(self, get):
        self.user.is_staff = True
        self.user.save()
        self.assertContains(self.client.get(self.url), "WHEEL_SIZE_API_KEY")
        get.assert_not_called()
