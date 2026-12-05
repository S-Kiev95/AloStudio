"""Transcribe las notas de voz de prueba y mide el resultado.

  python transcribir.py whisper-base | whisper-small | openai-mini | openai

Por sistema: memoria, tiempo por audio, errores de palabras contra el texto
real (WER), y si la búsqueda encuentra el audio a partir de su transcripción,
usando el Gemma de texto que ya corre en el servidor (127.0.0.1:8100).
La clave de OpenAI se lee de ~/AloStudio/.env.local y nunca se imprime.
"""

import json
import re
import resource
import sys
import time
import unicodedata
from pathlib import Path

import httpx
import numpy as np

BASE = Path.home() / "pruebas/multimodal"
datos = json.loads((BASE / "datos.json").read_text())
SISTEMA = sys.argv[1]
AUDIOS = sorted(datos["audios"])


def rss_mb():
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) // 1024


def palabras(texto):
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9ñ]+", t)


def wer(ref, hyp):
    r, h = palabras(ref), palabras(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev = cur
    return d[len(h)] / max(len(r), 1)


out = {"sistema": SISTEMA, "audios": {}}
t0 = time.perf_counter()

if SISTEMA.startswith("whisper"):
    from faster_whisper import WhisperModel

    model = WhisperModel(SISTEMA.split("-")[1], device="cpu", compute_type="int8", cpu_threads=2)
    out["carga_s"] = round(time.perf_counter() - t0, 1)
    out["ram_tras_cargar_mb"] = rss_mb()

    def transcribir(path):
        # Decodificado acá: faster-whisper 1.2.1 abre el archivo con un
        # argumento que av 19 ya no acepta (metadata_errors).
        import soundfile as sf

        audio, rate = sf.read(path, dtype="float32")
        assert rate == 16000
        segs, _ = model.transcribe(audio, language="es", beam_size=5, vad_filter=False)
        return " ".join(s.text.strip() for s in segs)
else:
    key = next(
        line.split("=", 1)[1].strip().strip('"')
        for line in (Path.home() / "AloStudio/.env.local").read_text().splitlines()
        if line.startswith("OPENAI_API_KEY=")
    )
    modelo = {"openai-mini": "gpt-4o-mini-transcribe", "openai": "gpt-4o-transcribe"}[SISTEMA]

    def transcribir(path):
        with open(path, "rb") as fh:
            r = httpx.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {key}"},
                data={"model": modelo, "language": "es"},
                files={"file": (path.name, fh, "audio/ogg")},
                timeout=120,
            )
        r.raise_for_status()
        return r.json()["text"]

textos = {}
for name in AUDIOS:
    t = time.perf_counter()
    textos[name] = transcribir(BASE / "audios" / f"{name}.ogg")
    out["audios"][name] = {
        "tiempo_s": round(time.perf_counter() - t, 2),
        "wer": round(wer(datos["audios"][name], textos[name]), 3),
        "texto": textos[name],
    }
out["wer_medio"] = round(float(np.mean([a["wer"] for a in out["audios"].values()])), 3)
out["ram_pico_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024


def embed(textos_, task):
    r = httpx.post(
        "http://127.0.0.1:8100/embed",
        json={"task": task, "inputs": [{"text": x, "title": None} for x in textos_]},
        timeout=300,
    )
    r.raise_for_status()
    return [np.asarray(v) / np.linalg.norm(v) for v in r.json()["vectors"]]


docs = dict(zip(AUDIOS, embed([textos[a] for a in AUDIOS], "document")))
qs = list(datos["queries_audio"])
qv = dict(zip(qs, embed(qs, "query")))
rr, hit1, detalle = [], 0, []
for q, good in datos["queries_audio"].items():
    rank = sorted((round(1 - float(qv[q] @ v), 3), k) for k, v in docs.items())
    pos = next(i for i, (_, k) in enumerate(rank) if k in good)
    rr.append(1 / (pos + 1))
    hit1 += pos == 0
    detalle.append({"consulta": q, "puesto": pos + 1,
                    "dist_correcto": [d for d, k in rank if k in good],
                    "mejor_mal": next(d for d, k in rank if k not in good)})
out["busqueda"] = {"MRR": round(sum(rr) / len(rr), 3), "acierto_1": f"{hit1}/{len(qs)}", "detalle": detalle}
(BASE / f"transcripcion-{SISTEMA}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps({k: v for k, v in out.items() if k != "audios"}, ensure_ascii=False))
