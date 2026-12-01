"""Find media with recorded permission and fetch it from fixed providers."""

import json
import os
import re
from html import unescape
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, build_opener

from .scene_research import (
    BEATLES, MUSICBRAINZ, NoRedirect, USER_AGENT, candidates, key, object_rows, request_json
)

COMMONS = "https://commons.wikimedia.org"
PHOTO = "File:The Beatles Ed Sullivan 1964.jpg"
WIKIDATA = "https://www.wikidata.org"
JAMENDO = "https://api.jamendo.com"
LICENSE_PATH = re.compile(r"/(?:licenses/by/[234]\.0|publicdomain/zero/1\.0)/?")
AUDIO_FORMATS = {".m4a": "mov", ".mp3": "mp3", ".wav": "wav", ".ogg": "ogg", ".flac": "flac"}


def artist_key(value):
    return key(value).removeprefix("the ")


def allowed_license(url):
    if not isinstance(url, str):
        return False
    parsed = urlsplit(url)
    return (parsed.scheme in ("https", "http") and parsed.netloc == "creativecommons.org"
            and bool(LICENSE_PATH.fullmatch(parsed.path)) and not parsed.query and not parsed.fragment)


def trusted_url(url, kind):
    if not isinstance(url, str):
        return False
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != parsed.hostname or parsed.fragment:
        return False
    if kind == "photo":
        return parsed.hostname == "upload.wikimedia.org" and parsed.path.startswith("/wikipedia/commons/")
    return bool(re.fullmatch(r"prod-[0-9]+\.storage\.jamendo\.com", parsed.hostname or "")
                and re.fullmatch(r"/download/track/[0-9]+/mp3[12]/?", parsed.path))


def catalog_json(base, endpoint, params):
    if base not in {COMMONS, WIKIDATA, JAMENDO}:
        raise ValueError("Catálogo externo desconhecido.")
    try:
        request = Request(f"{base}{endpoint}?{urlencode(params)}", headers={"User-Agent": USER_AGENT})
        with build_opener(NoRedirect()).open(request, timeout=8) as response:
            data = response.read(1_000_001)
        decoded = json.loads(data) if len(data) <= 1_000_000 else {}
        return decoded if isinstance(decoded, dict) else {}
    except (OSError, ValueError):
        return {}


def download(url, kind, target):
    if not trusted_url(url, kind):
        raise ValueError("Endereço de mídia fora do catálogo permitido.")
    limit = 12 * 1024 * 1024 if kind == "photo" else 32 * 1024 * 1024
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with build_opener(NoRedirect()).open(request, timeout=12) as response:
        data = response.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError("A mídia do catálogo excede o limite do estúdio.")
    target.write_bytes(data)


def local_media(root, artist, kind):
    is_track = kind == "tracks"
    inbox = (root / "inbox").resolve()
    path = inbox / "band-library.json"
    if not path.is_file():
        return None
    try:
        if path.stat().st_size > 128_000:
            raise ValueError("Biblioteca acima do limite.")
        manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        raise ValueError("Revise o cadastro inbox/band-library.json.") from None
    if not isinstance(manifest, dict):
        raise ValueError("Revise o cadastro inbox/band-library.json.")
    for row in object_rows(manifest.get(kind)):
        if artist_key(row.get("artist")) != artist_key(artist):
            continue
        required = ("title", "authorization", "file") if is_track else ("authorization", "file")
        if not all(isinstance(row.get(field), str) and row[field].strip() for field in required):
            continue
        file = (inbox / row["file"]).resolve()
        suffixes = AUDIO_FORMATS if is_track else {".jpg", ".jpeg", ".png", ".webp"}
        if file.parent == inbox and file.suffix.lower() in suffixes and file.is_file():
            return {"title": row["title"][:160] if is_track else "", "artist": row["artist"][:120], "file": file,
                    "authorization": row["authorization"][:500],
                    "author": "Acervo local",
                    "license": "Autorização declarada na biblioteca local"}
    return None


def local_track(root, artist):
    return local_media(root, artist, "tracks")


def local_art(root, artist, title):
    inbox = (root / "inbox").resolve()
    manifest = inbox / "band-library.json"
    if not manifest.is_file():
        return None
    for row in object_rows(json.loads(manifest.read_text(encoding="utf-8-sig")).get("art")):
        if artist_key(row.get("artist")) != artist_key(artist) or key(row.get("title")) != key(title):
            continue
        kit = {}
        for field, extensions in (
            ("master", {".jpg", ".jpeg", ".png", ".webp"}),
            ("opening", {".jpg", ".jpeg", ".png", ".webp"}),
            ("intro", {".jpg", ".jpeg", ".png", ".webp"}),
            ("rig", {".json"}),
        ):
            value = row.get(field)
            if field in {"opening", "intro"} and value is None:
                continue
            if not isinstance(value, str) or not value:
                raise ValueError("Cadastre o Frame Mestre e seu rig na biblioteca local.")
            file = (inbox / value).resolve()
            if file.parent != inbox or file.suffix.lower() not in extensions or not file.is_file():
                raise ValueError("Arte ou rig cadastrado fora da biblioteca local.")
            kit[field] = file
        kit["placard"] = row.get("placard") is not False
        if "intro" in kit:
            kit["cover_crop"] = row.get("cover_crop")
        return kit
    return None


def jamendo_track(artist):
    client = os.environ.get("JAMENDO_CLIENT_ID", "")
    if not client:
        return None
    data = catalog_json(JAMENDO, "/v3.0/tracks/", {
        "client_id": client, "format": "json", "artist_name": artist, "limit": 25,
        "include": "licenses", "order": "popularity_total", "audiodlformat": "mp32",
    })
    for row in object_rows(data.get("results")):
        name = row.get("name")
        if (artist_key(row.get("artist_name")) == artist_key(artist)
                and row.get("audiodownload_allowed") is True and isinstance(name, str) and name.strip()
                and allowed_license(row.get("license_ccurl")) and trusted_url(row.get("audiodownload"), "audio")):
            return {"title": name[:160], "artist": row["artist_name"][:120], "url": row["audiodownload"],
                    "source": f"https://www.jamendo.com/track/{row['id']}" if str(row.get("id", "")).isdigit() else JAMENDO,
                    "license": row["license_ccurl"]}
    return None


def resolve_artist(name, local):
    if artist_key(name) == "beatles" and local:
        return BEATLES
    phrase = name.replace("\\", "\\\\").replace('"', '\\"')
    response = request_json(f"{MUSICBRAINZ}/ws/2/artist", {
        "query": f'artist:"{phrase}"', "fmt": "json", "limit": 15,
    })
    found = candidates(response, name)
    if not found and local:
        return {"id": "", "name": local["artist"], "origin": ""}
    if len(found) != 1:
        raise ValueError("Artista não identificado de forma única no catálogo. Confira o nome ou cadastre a faixa na biblioteca.")
    return found[0]


def artist_photo(artist):
    if artist["id"] == BEATLES["id"]:
        title = PHOTO
    else:
        artist_data = request_json(f"{MUSICBRAINZ}/ws/2/artist/{artist['id']}", {"inc": "url-rels", "fmt": "json"}) or {}
        ids = [
            re.fullmatch(r"https?://www\.wikidata\.org/wiki/(Q[1-9][0-9]*)", relation.get("url", {}).get("resource", ""))
            for relation in object_rows(artist_data.get("relations")) if relation.get("type") == "wikidata"
        ]
        entity_id = next((match[1] for match in ids if match), None)
        if not entity_id:
            raise ValueError("O catálogo do artista não aponta para uma foto identificada no Wikidata.")
        claims = catalog_json(WIKIDATA, "/w/api.php", {
            "action": "wbgetclaims", "entity": entity_id, "property": "P18", "format": "json",
        })
        values = [(claim.get("mainsnak") or {}).get("datavalue") or {}
                  for claim in object_rows(claims.get("claims", {}).get("P18")) if claim.get("rank") != "deprecated"]
        file = next((value["value"] for value in values if isinstance(value.get("value"), str)), None)
        if not file:
            raise ValueError("Não encontrei uma foto de referência vinculada a este artista.")
        title = f"File:{file}"
    data = catalog_json(COMMONS, "/w/api.php", {
        "action": "query", "titles": title, "prop": "imageinfo", "iiprop": "url|extmetadata|size|mime",
        "format": "json", "formatversion": 2,
    })
    page = next(iter(object_rows(data.get("query", {}).get("pages"))), {})
    info = next(iter(object_rows(page.get("imageinfo"))), {})
    metadata = info.get("extmetadata", {})
    license_url = metadata.get("LicenseUrl", {}).get("value", "")
    public_domain = (metadata.get("LicenseShortName", {}).get("value") == "Public domain"
                     and metadata.get("Copyrighted", {}).get("value") == "False")
    if (metadata.get("Restrictions", {}).get("value") or not (public_domain or allowed_license(license_url))
            or not trusted_url(info.get("url"), "photo")
            or info.get("mime") not in {"image/jpeg", "image/png", "image/webp"}
            or not 0 < info.get("size", 0) <= 12 * 1024 * 1024):
        raise ValueError("Não encontrei foto reutilizável do artista com os metadados exigidos.")
    author = metadata.get("Artist", {}).get("value", "").split("</a>", 1)[0]
    author = unescape(re.sub(r"<[^>]*>", "", author)).strip()[:200]
    if not (public_domain or author):
        raise ValueError("A foto exige atribuição, mas o catálogo não informa o autor.")
    return {
        "url": info["url"], "source": f"{COMMONS}/wiki/{quote(title.replace(' ', '_'))}",
        "license": "Domínio público segundo o Commons" if public_domain else license_url,
        "author": author or "Autor não informado",
    }
