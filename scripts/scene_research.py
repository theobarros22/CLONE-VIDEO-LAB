"""Research a track and build the backdrop for the pre-Frame-Mestre review."""

import json
import random
import re
import threading
import time
import unicodedata
from collections import Counter
from email.utils import parsedate_to_datetime
from io import BytesIO
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from PIL import Image, ImageDraw, ImageFont


MUSICBRAINZ = "https://musicbrainz.org"
LRCLIB = "https://lrclib.net"
BEATLES_ID = "b10bbbfc-cf9e-42e0-be17-e2c3e1d2600d"
BEATLES = {"id": BEATLES_ID, "name": "The Beatles", "origin": "Liverpool"}
BEATLES_SOURCE = "https://www.thebeatles.com/dont-let-me-down-0"
UUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
USER_AGENT = "CloneVideoLab/1.0 (https://github.com/theobarros22/CLONE-VIDEO-LAB)"
PROVIDER_DELAYS = {MUSICBRAINZ: 1.05, LRCLIB: .5}
PROVIDER_LOCKS = {provider: threading.Lock() for provider in PROVIDER_DELAYS}
PROVIDER_READY = dict.fromkeys(PROVIDER_DELAYS, 0.0)
PROVIDER_COOLDOWN = dict.fromkeys(PROVIDER_DELAYS, 0.0)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(url, params):
    provider = f"https://{urlsplit(url).hostname}"
    with PROVIDER_LOCKS[provider]:
        now = time.monotonic()
        if now < PROVIDER_COOLDOWN[provider]:
            return None
        time.sleep(max(0, PROVIDER_READY[provider] - now))
        PROVIDER_READY[provider] = time.monotonic() + PROVIDER_DELAYS[provider]
        try:
            request = Request(f"{url}?{urlencode(params)}", headers={"User-Agent": USER_AGENT})
            with build_opener(NoRedirect()).open(request, timeout=5) as response:
                body = response.read(768 * 1024 + 1)
            return json.loads(body) if len(body) <= 768 * 1024 else None
        except HTTPError as error:
            if error.code in (429, 503):
                retry = error.headers.get("Retry-After", "")
                try:
                    delay = int(retry) if retry.isdecimal() else parsedate_to_datetime(retry).timestamp() - time.time()
                except (ValueError, OverflowError):
                    delay = 60
                PROVIDER_COOLDOWN[provider] = time.monotonic() + max(0, delay)
        except (OSError, ValueError):
            pass
    return None


def key(value):
    if not isinstance(value, str):
        return ""
    text = unicodedata.normalize("NFKD", value.casefold().replace("’", "'").replace("'", ""))
    return " ".join(re.findall(r"[^\W_]+", "".join(c for c in text if not unicodedata.combining(c))))


def input_text(payload, name, maximum, *, required=False, multiline=False):
    value = payload.get(name, "")
    if not isinstance(value, str) or len(value) > maximum:
        raise ValueError(f"Campo inválido: {name}.")
    if any(ord(c) < 32 and not (multiline and c in "\r\n\t") for c in value):
        raise ValueError(f"Campo inválido: {name}.")
    if required and not key(value):
        raise ValueError("Informe o nome do artista ou da banda.")
    return value.strip()


def candidates(result, artist):
    wanted = key(artist).removeprefix("the ")
    entries = result.get("artists", []) if isinstance(result, dict) else []
    matches = {}
    for entry in object_rows(entries):
        artist_id = entry.get("id", "")
        name = entry.get("name")
        aliases = [alias.get("name") for alias in object_rows(entry.get("aliases"))]
        if (isinstance(artist_id, str) and UUID.fullmatch(artist_id) and isinstance(name, str)
                and any(key(label).removeprefix("the ") == wanted for label in [name, *aliases])):
            # begin-area is the place of formation/birth. "area" is the associated region.
            area = entry.get("begin-area")
            matches[artist_id] = {
                "id": artist_id, "name": name[:120], "origin": metadata_text(area, "name"),
                "detail": metadata_text(entry, "disambiguation"),
            }
    return list(matches.values())


def object_rows(value):
    return (item for item in value if isinstance(item, dict)) if isinstance(value, list) else ()


def metadata_text(record, field):
    text = record.get(field) if isinstance(record, dict) else None
    return " ".join(text.split())[:160] if isinstance(text, str) else ""


THEMES = {
    "Afeto": ("love lovely heart hearts together sweetheart baby amor amar amada coracao carinho saudade juntos",
              "luz âmbar nas janelas, céu azul-acinzentado e um palco próximo do público"),
    "Viagem e liberdade": ("road roads journey flight fly train freedom travel driving estrada viagem viajar viajei liberdade trem caminho",
                           "planos que se afastam no horizonte e caminhos recortados no papel"),
    "Noite e cidade": ("night nights street streets neon city lights midnight noite madrugada rua ruas cidade luzes",
                       "céu índigo, fachadas em camadas e janelas acesas"),
    "Natureza": ("sea ocean river rain waves mountain forest sky mar oceano rio chuva floresta montanha ceu vento",
                 "vegetação, água e terreno recortados em camadas orgânicas"),
    "Memória e despedida": ("remember memory memories goodbye farewell gone forever lembrar memoria adeus despedida partida",
                            "papel envelhecido, luz difusa e camadas que se perdem ao fundo"),
}


def lyric_theme(lyrics):
    words = Counter(key(lyrics).split())
    scores = {theme: sum(min(3, words[word]) for word in vocabulary.split())
              for theme, (vocabulary, _) in THEMES.items()}
    high = max(scores.values())
    winners = [theme for theme, score in scores.items() if score == high]
    return winners[0] if high >= 2 and len(winners) == 1 else ""


def research_scene(payload, *, fetch=request_json):
    if not isinstance(payload, dict):
        raise ValueError("Envie os dados como um objeto JSON.")
    artist = input_text(payload, "artist", 120, required=True)
    track = input_text(payload, "track", 160)
    lyrics = input_text(payload, "lyrics", 12000, multiline=True)
    selected = input_text(payload, "artist_id", 36)
    if selected and not UUID.fullmatch(selected):
        raise ValueError("Identificador de artista inválido.")

    # Quote the Lucene phrase so that its contents remain search data.
    phrase = artist.replace("\\", "\\\\").replace('"', '\\"')
    found = fetch(f"{MUSICBRAINZ}/ws/2/artist", {"query": f'artist:"{phrase}"', "fmt": "json", "limit": 15})
    matches = candidates(found, artist)
    beatles = key(artist).removeprefix("the ") == "beatles"
    example = beatles and key(track) == "dont let me down"
    if example and not selected:
        selected = BEATLES_ID
    if selected:
        choice = next((item for item in matches if item["id"] == selected), None)
        if choice is None and beatles and selected == BEATLES_ID:
            choice = BEATLES
        if choice is None and found is None:
            raise ValueError("O catálogo está indisponível agora. Pesquise novamente quando o serviço voltar.")
        if choice is None:
            raise ValueError("O artista selecionado não corresponde aos resultados atuais.")
    elif len(matches) > 1:
        return {"status": "choose_artist", "artists": matches}
    else:
        choice = next(iter(matches), None)
        if choice is None and found is None and beatles:
            choice = BEATLES

    if not track:
        tracks = []
        if choice:
            recordings = fetch(f"{MUSICBRAINZ}/ws/2/recording", {
                "artist": choice["id"], "fmt": "json", "limit": 25,
            })
            if isinstance(recordings, dict):
                titles = [metadata_text(item, "title") for item in object_rows(recordings.get("recordings"))]
                tracks = list(dict.fromkeys(filter(None, titles)))[:10]
            if not tracks and choice["id"] == BEATLES_ID:
                tracks = ["Don't Let Me Down"]
        return {"status": "choose_track", "tracks": tracks, "artist_id": choice["id"] if choice else ""}

    sources = []
    if choice:
        sources.append({"label": "Cadastro do artista no MusicBrainz", "url": f"{MUSICBRAINZ}/artist/{choice['id']}"})
    origin = choice["origin"] if choice else ""
    artist_name = choice["name"] if choice else artist
    if example and selected == BEATLES_ID:
        artist_name = "The Beatles"
        origin = origin or "Liverpool"
        context = ("Liverpool inspira o porto e as fachadas de tijolo. A apresentação no telhado da Apple Records, "
                   "em Savile Row, Londres, orienta o segundo plano.")
        sources.append({"label": "História da faixa no site oficial dos Beatles", "url": BEATLES_SOURCE})
    else:
        context = f"Use {origin} como referência geográfica para formas e materiais do fundo." if origin else ""

    basis = "letra informada" if lyrics else ""
    # Namesake artists with a selected ID need locally supplied lyrics. LRCLIB identifies by name only.
    if not lyrics and (len(matches) <= 1 or example and selected == BEATLES_ID):
        records = fetch(f"{LRCLIB}/api/search", {"track_name": track, "artist_name": artist_name})
        for record in object_rows(records):
            plain_lyrics = record.get("plainLyrics")
            if (key(record.get("artistName", "")) == key(artist_name)
                    and key(record.get("trackName", "")) == key(track)
                    and isinstance(plain_lyrics, str) and plain_lyrics.strip() and not record.get("instrumental")):
                lyrics = plain_lyrics[:12000]
                basis = "letra localizada no LRCLIB"
                if isinstance(record.get("id"), int):
                    sources.append({"label": "Registro da faixa no LRCLIB", "url": f"{LRCLIB}/tracks/{record['id']}"})
                break
    theme = lyric_theme(lyrics)
    if not theme and example and selected == BEATLES_ID:
        theme, basis = "Afeto", "história oficial da faixa"
    visual = THEMES[theme][1] if theme else "palco neutro, com espaço para definir o tema após a pesquisa"
    prompt = " ".join(filter(None, (
        "Fundo vertical 9:16 para o Frame Mestre Banda de Papel. Recortes de Canson fosco, sombras curtas",
        "nas sobreposições, espaço livre para a placa no alto e para o elenco de corpo inteiro no piso.",
        f"Direção de arte: {visual}.", context,
    )))
    return {
        "status": "ready", "artist": artist_name, "track": track, "origin": origin,
        "theme": theme or "Tema em aberto", "basis": basis or "cenário provisório",
        "context": context, "prompt": prompt, "sources": sources,
        "setting": "liverpool-london" if example and selected == BEATLES_ID else
                   "natureza" if theme in {"Natureza", "Viagem e liberdade"} else "palco",
    }


def scene_png(scene):
    """Raster backdrop with reserved space for the nameplate, cast and visible feet."""
    rng = random.Random(scene["setting"])
    theme = scene["theme"]
    palettes = {
        "Afeto": ("#17293b", "#677e8c", "#ad7658", "#e4b880", "#efcea1"),
        "Viagem e liberdade": ("#254c55", "#789485", "#767c55", "#e5c478", "#d4b07e"),
        "Natureza": ("#243f49", "#708e7a", "#4a634e", "#d4c67f", "#bfac84"),
        "Noite e cidade": ("#142441", "#415575", "#4e526c", "#dcaa75", "#9d8a83"),
        "Memória e despedida": ("#383746", "#887d81", "#8a645e", "#ddae86", "#d3b394"),
    }
    sky, far, near, glow, floor = palettes.get(theme, ("#26373e", "#687b80", "#7e857b", "#e0bd89", "#b9a184"))
    image = Image.new("RGB", (540, 960), sky)
    draw = ImageDraw.Draw(image)
    draw.ellipse((363, 205, 434, 276), fill=glow)
    if scene["setting"] == "liverpool-london":
        draw.polygon([(0, 575), (155, 482), (265, 569), (420, 469), (540, 542), (540, 775), (0, 775)], fill=far)
        for x, height in ((0, 142), (51, 188), (103, 156), (166, 120), (352, 122), (397, 161), (449, 119), (500, 146)):
            y = 685 - height
            draw.polygon(((x - 4, y + 22), (x + 22, y), (x + 52, y + 22), (x + 52, 725), (x - 4, 725)), fill="#241f26")
            draw.polygon(((x - 5, y + 16), (x + 18, y - 5), (x + 48, y + 16), (x + 48, 713), (x - 5, 713)), fill=near)
            for wx in (x + 4, x + 26):
                for wy in range(y + 34, 692, 29):
                    draw.rectangle((wx, wy, wx + 10, wy + 14), fill=glow)
        # Clock tower silhouette and a waterfront drawn as separate layers.
        draw.polygon(((430, 560), (430, 402), (438, 381), (443, 357), (448, 382), (455, 401), (455, 572)), fill="#29343e")
        draw.ellipse((435, 418, 451, 434), fill=glow)
        draw.line(((443, 420), (443, 426), (449, 426)), fill=sky, width=2)
        draw.rectangle((0, 714, 540, 760), fill=far)
        for x in range(0, 538, 47):
            y = rng.randrange(720, 751)
            draw.line((x, y, x + 27, y - 2), fill=glow, width=2)
    elif scene["setting"] == "natureza":
        draw.polygon([(0, 480), (77, 365), (194, 505), (328, 389), (540, 515), (540, 820), (0, 820)], fill=far)
        draw.polygon([(0, 576), (165, 492), (271, 572), (408, 478), (540, 536), (540, 800), (0, 800)], fill=near)
        draw.polygon([(273, 580), (289, 580), (245, 705), (338, 806), (218, 806), (199, 705)], fill=glow)
    else:
        draw.rounded_rectangle((73, 188, 468, 760), radius=140, fill=far)
        draw.rounded_rectangle((101, 211, 439, 760), radius=124, fill=sky)
        for i in range(5):
            x = 12 + 19 * i
            draw.ellipse((x - 24, 287, x + 22, 772), fill=near if i % 2 else far)
            draw.ellipse((518 - x, 287, 564 - x, 772), fill=near if i % 2 else far)
        draw.line((40, 398, 499, 398), fill=glow, width=2)
        for x in range(42, 513, 43):
            draw.ellipse((x, 397, x + 10, 410), fill=glow)
    if scene["origin"]:
        # The city appears as a production reference on the scenery, below the title area.
        label = scene["origin"][:42]
        font = ImageFont.load_default(size=13)
        width = draw.textlength(label, font=font)
        draw.rounded_rectangle((24, 712, 44 + width, 739), radius=2, fill=sky, outline=glow)
        draw.text((34, 725), label, anchor="lm", font=font, fill=glow)
    draw.polygon(((0, 772), (540, 772), (540, 960), (0, 960)), fill="#302624")
    draw.polygon(((0, 759), (540, 759), (540, 945), (0, 945)), fill=floor)
    for y in (775, 820, 879):
        draw.line((0, y, 540, y), fill=glow, width=2)
    texture = Image.frombytes("L", image.size, bytes(rng.randrange(100, 157) for _ in range(540 * 960))).convert("RGB")
    image = Image.blend(image, texture, .07).resize((1080, 1920), Image.Resampling.LANCZOS)
    output = BytesIO()
    image.save(output, "PNG")
    return output.getvalue()
