"""
Module pour interroger OpenStreetMap et Nominatim pour trouver des villes et commerces.
"""

import httpx
import difflib
import urllib.parse
from typing import List, Dict, Any, Optional

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"


async def search_city(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Cherche une ville via Nominatim.

    Args:
        query: nom de la ville
        limit: nombre maximum de résultats

    Returns:
        Liste des villes trouvées avec {name, display_name, lat, lon, postcode, importance, address_type}
    """
    try:
        params = {
            "q": query,
            "format": "json",
            "addressdetails": "1",
            "accept-language": "fr",
            "limit": str(limit),
        }
        headers = {"User-Agent": "TelegramCommerceBot/1.0"}

        async with httpx.AsyncClient(timeout=10.0, headers=headers) as client:
            response = await client.get(NOMINATIM_URL, params=params)
            response.raise_for_status()
            data = response.json()

            results = []
            for item in data:
                address = item.get("address", {})
                postcode = address.get("postcode", "")

                # Récupérer le bbox (format: [lat_min, lat_max, lon_min, lon_max])
                bbox = item.get("boundingbox", [])
                if bbox:
                    # Convertir pour Overpass: [south, west, north, east]
                    bbox_overpass = f"{bbox[0]},{bbox[2]},{bbox[1]},{bbox[3]}"
                else:
                    bbox_overpass = None

                result = {
                    "name": item.get("name", ""),
                    "display_name": item.get("display_name", ""),
                    "lat": float(item.get("lat", 0)),
                    "lon": float(item.get("lon", 0)),
                    "postcode": postcode,
                    "importance": float(item.get("importance", 0)),
                    "address_type": item.get("type", ""),
                    "bbox": bbox_overpass,
                }
                results.append(result)

            return results

    except httpx.HTTPError as e:
        print(f"Erreur HTTP lors de la requête Nominatim: {e}")
        return []
    except Exception as e:
        print(f"Erreur lors de la requête Nominatim: {e}")
        return []


def score_city_matches(query: str, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Trie les villes par similarité avec la requête.

    Args:
        query: nom saisi par l'utilisateur
        results: résultats de search_city

    Returns:
        Résultats triés par score de similarité, avec flag is_exact
    """
    if not results:
        return []

    scored = []
    for result in results:
        # Comparer avec le nom seul (pas le display_name complet)
        name = result["name"].lower()
        query_lower = query.lower()

        matcher = difflib.SequenceMatcher(None, query_lower, name)
        ratio = matcher.ratio()

        # is_exact si ratio > 0.85 et la première lettre match
        is_exact = ratio > 0.85 and name[0] == query_lower[0]

        scored.append({
            **result,
            "similarity_score": ratio * result["importance"],
            "ratio": ratio,
            "is_exact": is_exact,
        })

    # Trier par is_exact (True d'abord), puis par similarity_score
    scored.sort(key=lambda x: (-x["is_exact"], -x["similarity_score"]))
    return scored[:5]  # Retourner les 5 meilleurs


async def search_businesses(
    bbox: str,
    osm_tags: List[Dict[str, str]],
    limit: int = 30,
) -> List[Dict[str, Any]]:
    """
    Cherche des commerces dans un bbox via Overpass.

    Args:
        bbox: "south,west,north,east"
        osm_tags: liste de dicts {tag_key: tag_value}
        limit: nombre maximum de résultats par type

    Returns:
        Liste des commerces avec {name, phone, website, lat, lon, osm_type, osm_id}
    """
    # Construire la requête Overpass avec union de tous les tags
    sub_queries = []
    for tag_dict in osm_tags:
        tags_str = "".join([f'["{key}"="{value}"]' for key, value in tag_dict.items()])
        sub_queries.append(f"node{tags_str}({bbox});")
        sub_queries.append(f"way{tags_str}({bbox});")

    sub_query_str = "\n".join(sub_queries)

    overpass_query = f"""
    [out:json][timeout:25];
    (
      {sub_query_str}
    );
    out center;
    """

    try:
        headers = {"User-Agent": "TelegramCommerceBot/1.0"}
        async with httpx.AsyncClient(timeout=30.0, headers=headers) as client:
            response = await client.post(OVERPASS_URL, data=overpass_query)
            response.raise_for_status()
            data = response.json()

            if "error" in data:
                print(f"Erreur Overpass: {data['error']}")
                return []

            results = []
            for element in data.get("elements", [])[:limit]:
                tags = element.get("tags", {})

                # Récupérer les coordonnées
                lat = element.get("lat")
                lon = element.get("lon")
                if lat is None or lon is None:
                    if "center" in element:
                        lat = element["center"]["lat"]
                        lon = element["center"]["lon"]
                    else:
                        continue

                result = {
                    "name": tags.get("name", "Sans nom"),
                    "phone": tags.get("phone") or tags.get("contact:phone"),
                    "website": tags.get("website") or tags.get("contact:website"),
                    "lat": lat,
                    "lon": lon,
                    "osm_type": element["type"],
                    "osm_id": element["id"],
                    "address": tags.get("addr:full") or tags.get("addr:street"),
                }
                results.append(result)

            return results

    except httpx.HTTPError as e:
        print(f"Erreur HTTP lors de la requête Overpass: {e}")
        return []
    except Exception as e:
        print(f"Erreur lors de la requête Overpass: {e}")
        return []


def format_business(business: Dict[str, Any]) -> str:
    """
    Formate un commerce en texte lisible.

    Args:
        business: dictionnaire commerce

    Returns:
        Chaîne formatée pour Telegram
    """
    lines = [f"🔹 {business['name']}"]

    if business.get("address"):
        lines.append(f"   📍 {business['address']}")

    if business.get("phone"):
        lines.append(f"   ☎️ {business['phone']}")

    if business.get("website"):
        website = business["website"]
        if not website.startswith("http"):
            website = "https://" + website
        lines.append(f"   🌐 {website}")

    # Lien OSM
    osm_type = business["osm_type"]
    osm_id = business["osm_id"]
    lines.append(f"   https://www.openstreetmap.org/{osm_type}/{osm_id}")

    return "\n".join(lines)
