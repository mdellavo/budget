"""Google Places API client for merchant enrichment."""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from difflib import SequenceMatcher

import requests  # type: ignore[import-untyped]

logger = logging.getLogger(__name__)

PLACES_API_URL = "https://places.googleapis.com/v1/places:searchText"
FIELD_MASK = (
    "places.id,"
    "places.displayName,"
    "places.formattedAddress,"
    "places.nationalPhoneNumber,"
    "places.websiteUri,"
    "places.types"
)


class PlacesClient:
    def __init__(self) -> None:
        self.api_key = os.environ.get("GOOGLE_PLACES_API_KEY", "")

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def lookup(self, name: str, location: str | None) -> dict | None:
        """Search Google Places for a merchant by name + optional location.

        Returns a dict of enrichment fields on a confident match, or None if
        the API is not configured, returns no results, or the top result name
        is too dissimilar from the queried merchant name.
        """
        if not self.api_key:
            return None

        query = f"{name} {location}" if location else name
        payload = {"textQuery": query, "maxResultCount": 1}
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": self.api_key,
            "X-Goog-FieldMask": FIELD_MASK,
        }
        try:
            resp = requests.post(
                PLACES_API_URL, json=payload, headers=headers, timeout=10
            )
            resp.raise_for_status()
            places = resp.json().get("places", [])
        except Exception:
            logger.exception("Places API request failed for %r", query)
            return None

        if not places:
            logger.info("Places API returned no results for %r", query)
            return None

        place = places[0]
        result_name = place.get("displayName", {}).get("text", "")

        ratio = SequenceMatcher(None, name.lower(), result_name.lower()).ratio()
        if ratio < 0.4:
            logger.info(
                "Places match rejected: %r vs %r (ratio=%.2f)", name, result_name, ratio
            )
            return None

        raw_website = place.get("websiteUri", "") or ""
        website = (
            raw_website.replace("https://", "").replace("http://", "").rstrip("/")
            or None
        )

        return {
            "place_id": place.get("id"),
            "formatted_address": place.get("formattedAddress"),
            "phone": place.get("nationalPhoneNumber"),
            "website": website,
            "google_types": json.dumps(place.get("types", [])),
            "place_fetched_at": datetime.utcnow(),
        }
