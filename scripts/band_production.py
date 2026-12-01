"""Persist and gate automatic productions on the exact frame reviewed by the user."""

import hashlib
import json
import math
import re
import subprocess
import threading
from pathlib import Path
from uuid import uuid4

from PIL import UnidentifiedImageError

from .band_media import AUDIO_FORMATS, artist_photo, download, jamendo_track, local_art, local_media, local_track, resolve_artist
from .band_stage import build_master, render_clip
from .scene_research import input_text, research_scene

LOCK = threading.RLock()
PRODUCTION_ID = re.compile(r"[a-f0-9]{32}")
INPUTS = ("frame.png", "scene.png", "rig.json", "audio.media")
ART_STANDARD = "banda-de-papel-referencia-v1"
ONGOING = set()


class ProductionStore:
    def __init__(self, root):
        self.root = root
        self.projects = root / "remakes" / "_band-automation"

    def directory(self, project_id):
        if not isinstance(project_id, str) or not PRODUCTION_ID.fullmatch(project_id):
            raise ValueError("Projeto inválido.")
        path = self.projects / project_id
        if not path.resolve().is_relative_to(self.projects.resolve()):
            raise ValueError("Projeto inválido.")
        return path

    def read(self, project_id):
        try:
            with LOCK:
                return json.loads((self.directory(project_id) / "project.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise ValueError("Projeto não encontrado.") from None

    def write(self, project):
        path = self.directory(project["id"])
        with LOCK:
            temp = path / "project.tmp"
            temp.write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(path / "project.json")
        return project

    def create(self, name):
        name = input_text({"artist": name}, "artist", 120, required=True)
        project = {"id": uuid4().hex, "artist": name, "status": "preparing"}
        with LOCK:
            self.directory(project["id"]).mkdir(parents=True)
            self.write(project)
        return project

    def update(self, project_id, **changes):
        with LOCK:
            return self.write({**self.read(project_id), **changes})

    def status(self, project_id):
        with LOCK:
            project = self.read(project_id)
            if project["status"] in {"awaiting_approval", "rendering", "done"} and project.get("art_standard") != ART_STANDARD:
                return self.update(project_id, status="error", message="Esta prévia é anterior ao padrão de arte atual. Monte um novo Frame Mestre.")
            if project["status"] in {"preparing", "rendering"} and (self.root, project_id) not in ONGOING:
                if project["status"] == "rendering":
                    return self.update(project_id, status="awaiting_approval", message="Render interrompido. Aprove novamente para repetir.")
                return self.update(project_id, status="error", message="Preparação interrompida. Pesquise a banda novamente.")
            return project

    def revision(self, project_id):
        path = self.directory(project_id)
        digest = hashlib.sha256()
        files = (*INPUTS, "intro.png") if (path / "intro.png").is_file() else INPUTS
        for filename in files:
            with (path / filename).open("rb") as binary:
                digest.update(hashlib.file_digest(binary, "sha256").digest())
        return digest.hexdigest()

    def review(self, project_id, data):
        with LOCK:
            if self.read(project_id)["status"] != "preparing":
                raise ValueError("Projeto fora da etapa de preparação.")
            return self.update(project_id, **data, status="awaiting_approval", art_standard=ART_STANDARD,
                               revision=self.revision(project_id))

    def approve(self, project_id, revision):
        with LOCK:
            project = self.read(project_id)
            if not isinstance(revision, str) or revision != project.get("revision"):
                raise ValueError("Abra o Frame Mestre desta versão para aprovar.")
            if project.get("art_standard") != ART_STANDARD:
                raise ValueError("Monte um novo Frame Mestre no padrão de arte atual.")
            if project["status"] in {"rendering", "done"}:
                return project, False
            if project["status"] != "awaiting_approval":
                raise ValueError("O Frame Mestre ainda não está disponível para aprovação.")
            if revision != self.revision(project_id):
                raise ValueError("Os arquivos mudaram após a prévia. Crie uma nova versão para revisar.")
            return self.update(project_id, status="rendering", message="Analisando a música e animando…"), True


def process_audio(track, directory):
    source = track.get("file")
    if source is None:
        source = directory / "download.mp3"
        download(track["url"], "audio", source)
    if not 0 < source.stat().st_size <= 180 * 1024 * 1024:
        raise ValueError("A faixa cadastrada excede o limite do estúdio ou está vazia.")
    audio = directory / "audio.media"
    subprocess.run([
        "ffmpeg", "-v", "error", "-nostdin", "-y", "-protocol_whitelist", "file,pipe",
        "-f", AUDIO_FORMATS[source.suffix.lower()], "-i", str(source), "-map", "0:a:0",
        "-t", "901", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", "-f", "wav", str(audio),
    ], check=True, capture_output=True, timeout=180)
    seconds = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(audio),
    ], timeout=10))
    if not math.isfinite(seconds) or not 0.5 <= seconds <= 900:
        raise ValueError("O estúdio aceita faixas de 0,5 a 900 segundos.")
    return seconds


def prepare(store, project_id):
    project = store.read(project_id)
    name = project["artist"]
    track = local_track(store.root, name) or jamendo_track(name)
    if not track:
        raise ValueError("Nenhuma faixa com autorização encontrada. Cadastre seu áudio autorizado na biblioteca do estúdio.")
    artist = resolve_artist(name, track if track.get("file") else None)
    folder = store.directory(project_id)
    photo = local_media(store.root, artist["name"], "photos") or artist_photo(artist)
    source = photo.get("file")
    if source is None:
        source = folder / "reference.image"
        download(photo["url"], "photo", source)
    scene = research_scene({"artist": artist["name"], "track": track["title"]})
    if scene["status"] != "ready":
        scene = {
            "artist": artist["name"], "track": track["title"], "origin": artist["origin"],
            "theme": "Tema em aberto", "setting": "palco", "sources": [], "basis": "cenário provisório",
        }
    source_info = {
        "photo": {k: photo[k] for k in ("author", "license", "source") if k in photo},
        "audio": {k: track[k] for k in ("artist", "title", "license", "source") if k in track},
    }
    kit = local_art(store.root, artist["name"], track["title"])
    cast = build_master(source, scene, folder, kit)
    if cast is None:
        (folder / "brief.json").write_text(json.dumps(scene, ensure_ascii=False), encoding="utf-8")
        return store.update(project_id, status="awaiting_art", sources=source_info,
                            message="Mídias localizadas. Importe a arte Banda de Papel ou configure o gerador de Frame Mestre.")
    duration = process_audio(track, folder)
    return store.review(project_id, {
        "artist": artist["name"], "title": track["title"], "duration": duration,
        "members": cast, "sources": source_info, "origin": scene["origin"], "theme": scene["theme"],
        "has_opening": (folder / "scene.png").read_bytes() != (folder / "frame.png").read_bytes(),
        "has_intro": (folder / "intro.png").is_file(),
        "message": "Confira o elenco, o fundo e os créditos antes de aprovar o Frame Mestre.",
    })


def render(store, project_id):
    project = store.read(project_id)
    if project["status"] != "rendering" or project["revision"] != store.revision(project_id):
        raise ValueError("A revisão aprovada não corresponde aos arquivos atuais.")
    photo, audio = (project["sources"][kind] for kind in ("photo", "audio"))
    credits = f"Foto adaptada: {photo['author']} | {photo['license']} | {photo.get('source', '')}."
    credits += f" Faixa: {audio['artist']} - {audio['title']} | {audio['license']} | {audio.get('source', '')}."
    method = render_clip(store.directory(project_id), project["duration"], credits, project["artist"], project["title"])
    return store.update(project_id, status="done", message="MP4 pronto para baixar.", motion=method, credits=credits)


def run_worker(store, project_id, operation):
    try:
        operation(store, project_id)
    except ValueError as error:
        state = "error" if operation is prepare else "awaiting_approval"
        store.update(project_id, status=state, message=str(error))
    except (OSError, subprocess.SubprocessError, UnidentifiedImageError, RuntimeError):
        state = "error" if operation is prepare else "awaiting_approval"
        store.update(project_id, status=state, message="A produção falhou ao ler a mídia ou executar o render.")
    finally:
        with LOCK:
            ONGOING.discard((store.root, project_id))


def start(store, name, executor):
    with LOCK:
        if sum(root == store.root for root, _ in ONGOING) >= 2:
            raise ValueError("A fila já está trabalhando em duas produções. Aguarde uma delas terminar.")
        job = store.create(name)
        ONGOING.add((store.root, job["id"]))
        executor.submit(run_worker, store, job["id"], prepare)
        return job


def approve(store, project_id, revision, executor):
    with LOCK:
        if sum(root == store.root for root, _ in ONGOING) >= 2:
            raise ValueError("A fila está ocupada. Tente aprovar novamente quando houver espaço.")
        job, enqueue = store.approve(project_id, revision)
        if enqueue:
            ONGOING.add((store.root, project_id))
            executor.submit(run_worker, store, project_id, render)
        return job
