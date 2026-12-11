"""Mide EmbeddingGemma 2 completo (texto + imagen + audio) en el VPS.

Recursos: carga, RAM, tiempo por audio (y por segundo de audio), por imagen.
Calidad: con consultas de texto, ¿encuentra la nota de voz / la imagen
correcta? Y como referencia, lo mismo contra el *texto* de cada audio, que es
lo que daría una transcripción perfecta.
"""

import json
import resource
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

BASE = Path.home() / "pruebas/multimodal"
datos = json.loads((BASE / "datos.json").read_text())
torch.set_num_threads(2)  # como el servicio en producción


def rss_mb() -> int:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) // 1024
    return 0


def peak_mb() -> int:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024


out: dict = {"recursos": {}, "formas": {}}
t0 = time.perf_counter()
from sentence_transformers import SentenceTransformer  # noqa: E402

model = SentenceTransformer(
    "google/embeddinggemma-2", device="cpu", model_kwargs={"torch_dtype": torch.float32}
)
out["recursos"]["carga_s"] = round(time.perf_counter() - t0, 1)
out["recursos"]["ram_tras_cargar_mb"] = rss_mb()


def norm(v):
    v = np.asarray(v, dtype=np.float32)
    return v / np.linalg.norm(v)


def encode_media(kind: str, value):
    """Prueba las formas plausibles de pasar un medio suelto; recuerda la que anda."""
    forms = [
        lambda: {kind: value},
        lambda: {"text": f"<|{kind}|>", kind: value},
    ]
    if kind == "audio":
        forms.append(lambda: {"text": "<|audio|>", "audio": {"array": value, "sampling_rate": 16000}})
    if kind in out["formas"]:
        forms = [forms[out["formas"][kind]]]
    last = None
    for i, f in enumerate(forms):
        try:
            v = model.encode(f(), convert_to_numpy=True)
            out["formas"].setdefault(kind, i)
            return norm(v)
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f"ninguna forma anduvo para {kind}: {last!r}")


# --- audios ---------------------------------------------------------------
audio_vec, audio_t = {}, {}
for name in datos["audios"]:
    data, rate = sf.read(BASE / "audios" / f"{name}.ogg", dtype="float32")
    assert rate == 16000
    t = time.perf_counter()
    audio_vec[name] = encode_media("audio", data)
    audio_t[name] = (round(time.perf_counter() - t, 2), round(len(data) / rate, 1))
out["audios"] = {k: {"segundos_audio": s, "tiempo_s": t} for k, (t, s) in audio_t.items()}

# --- imágenes -------------------------------------------------------------
img_vec, img_t = {}, {}
for path in sorted((BASE / "imagenes").glob("*.jpg")):
    t = time.perf_counter()
    img_vec[path.stem] = encode_media("image", str(path))
    img_t[path.stem] = round(time.perf_counter() - t, 2)
out["imagenes"] = img_t

# --- texto: consultas y "transcripción perfecta" --------------------------
def q(text):
    return norm(model.encode(text, prompt_name="SearchQuery", convert_to_numpy=True))


text_vec = {k: norm(model.encode(v, prompt_name="Document", convert_to_numpy=True)) for k, v in datos["audios"].items()}
out["recursos"]["ram_pico_mb"] = peak_mb()


def ranking(qv, pool):
    return sorted(((round(1 - float(qv @ v), 3), k) for k, v in pool.items()))


def evaluar(queries, pool):
    rows, rr, hit1 = [], [], 0
    for query, good in queries.items():
        r = ranking(q(query), pool)
        pos = next(i for i, (_, k) in enumerate(r) if k in good)
        rr.append(1 / (pos + 1))
        hit1 += pos == 0
        best_bad = next(d for d, k in r if k not in good)
        rows.append({"consulta": query, "puesto_correcto": pos + 1,
                     "dist_correcto": [d for d, k in r if k in good],
                     "dist_mejor_incorrecto": best_bad, "top3": [k for _, k in r[:3]]})
    return {"MRR": round(sum(rr) / len(rr), 3), "acierto_1": f"{hit1}/{len(queries)}", "detalle": rows}


out["audio_por_audio"] = evaluar(datos["queries_audio"], audio_vec)
out["audio_por_transcripcion"] = evaluar(datos["queries_audio"], text_vec)
out["imagen_por_texto"] = evaluar(datos["queries_imagen"], img_vec)
out["imagen_parecida"] = {
    k: ranking(img_vec[k], {o: v for o, v in img_vec.items() if o != k})[:2]
    for k in ("transferencia_1", "factura_1")
}
out["recursos"]["ram_pico_mb"] = peak_mb()
(BASE / "resultado.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(json.dumps(out, ensure_ascii=False, indent=1))
