"""MesBul araç ebat rehberi için Avrupa kataloğu."""
import hashlib
import json

import requests
from django.conf import settings
from django.core.cache import cache
from django.shortcuts import render
from django.views import View

from .views import AbonelikGerekli


class CatalogError(Exception):
    pass


def catalog(resource, filters):
    if not settings.WHEEL_SIZE_API_KEY:
        raise CatalogError("Wheel-Size bağlantısı için sunucuda WHEEL_SIZE_API_KEY tanımlanmalı.")
    digest = hashlib.sha256(json.dumps(filters, sort_keys=True).encode()).hexdigest()
    cache_key = f"wheel-size:eudm:{resource}:{digest}"
    rows = cache.get(cache_key)
    if rows is not None:
        return rows
    try:
        response = requests.get(
            f"https://api.wheel-size.com/v2/{resource}/",
            params={**filters, "region": "eudm", "user_key": settings.WHEEL_SIZE_API_KEY},
            timeout=(3, 8), allow_redirects=False,
        )
        if response.status_code in (401, 403):
            raise CatalogError("Wheel-Size erişimi reddetti. API anahtarı ve abonelik yetkisini kontrol edin.")
        if response.status_code == 429:
            raise CatalogError("Wheel-Size sorgu sınırına ulaşıldı. Daha sonra tekrar deneyin.")
        response.raise_for_status()
        rows = response.json()["data"]
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError
    except (requests.RequestException, KeyError, ValueError, TypeError):
        raise CatalogError("Wheel-Size kataloğuna şu anda ulaşılamıyor. Tekrar deneyin.") from None
    cache.set(cache_key, rows, 3600)
    return rows


STEPS = (
    ("make", "Marka", "makes"), ("model", "Model", "models"),
    ("year", "Model yılı", "years"), ("modification", "Motor / versiyon", "modifications"),
)


def wheel_pairs(vehicles):
    pairs = set()
    for vehicle in vehicles:
        for wheel in vehicle.get("wheels") or []:
            front = (wheel.get("front") or {}).get("tire") or ""
            rear = (wheel.get("rear") or {}).get("tire") or ""
            if front or rear:
                pairs.add((wheel.get("is_stock") is True, front, rear))
    return sorted(pairs, key=lambda pair: (not pair[0], pair[1], pair[2]))


class AracEbatView(AbonelikGerekli, View):
    def get(self, request):
        fields, selected, pairs = [], {}, []
        error = ""
        try:
            for key, label, resource in STEPS:
                options = {}
                for row in catalog(resource, selected):
                    value = str(row["slug"])
                    name = row.get("name") or value
                    generation = (row.get("generation") or {}).get("name")
                    options[value] = f"{name} · {generation}" if generation else name
                choice = request.GET.get(key, "")
                fields.append({"key": key, "label": label, "value": choice,
                               "options": sorted(options.items(), reverse=True) if key == "year" else options.items()})
                if choice not in options:
                    break
                selected[key] = choice
            if "modification" in selected:
                pairs = wheel_pairs(catalog("search/by_model", selected))
        except CatalogError as exc:
            error = str(exc)
        return render(request, "karsilastirma/_arac_secimleri.html", {
            "fields": fields, "pairs": pairs, "searched": "modification" in selected, "error": error,
        })
