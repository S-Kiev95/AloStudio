# IA local para la Ayuda

El botón Ayuda usa un modelo chico que corre en el servidor (llama.cpp).
`levantar.sh` lo levanta; `evaluar_ayuda.py` lo mide con los 30 casos de
`casos_ayuda.json` (dudas reales de agentes, más 6 que la ayuda no cubre).

## Mediciones (staging, limitado a 4 núcleos como la VPS de CTC, 2026-11-19)

| Ronda | Modelo | Correctas | Promedio | Máximo | Primera lectura |
|---|---|---|---|---|---|
| 1 | Qwen3 4B Instruct 2507 | 26/30 | 21 s | 39 s | 3 min |
| 2 | Qwen3 4B Instruct 2507 | 27/30 | 22 s | 47 s | 3 min |
| 2 | Qwen3 1.7B | 16/30 | 13 s | 21 s | 1,5 min |
| 3 | Qwen3 4B Instruct 2507 | 29/30 | 22 s | 41 s | 4 min |

- Entre rondas cambió la ayuda (separar usar y crear respuestas rápidas,
  Reportes a la izquierda, cómo se atiende una llamada) y los controles
  (flechas que no salen de un menú real, botones entre comillas que la
  ayuda no nombra).
- Qwen3 1.7B es más rápido pero dice que sabe cosas que AloStudio no hace
  (exportar a Excel, borrar la cuenta, verificación en dos pasos).
- Las 6 preguntas fuera de la ayuda las contesta "no lo encuentro" en unos
  8 segundos. En la ronda 3 el control frenó una respuesta inventada
  ("Enviar por correo").
- Leer cuesta ~12 tokens/s y escribir ~4 tokens/s: por eso la parte fija va
  primero y se reutiliza, y las respuestas son cortas.
- Memoria: ~4,5 GB con 8192 de contexto.

## Dos lugares: la Ayuda y la clasificación (2026-11-19, agente A)

Desde que Qwen también clasifica conversaciones (F10, Ajustes →
Clasificación → "Modelo local"), `levantar.sh` arranca llama-server con
dos lugares (`-np 2`) de 6144 tokens (`-c 12288`, unos 5 GB). La Ayuda usa
el lugar 0 (`local_llm.HELP_SLOT`) y conserva su comienzo leído; la
clasificación usa el 1 (`DECISIONS_SLOT`), de a una conversación, y nunca
le borra lo leído a la Ayuda. Si las dos coinciden, comparten la CPU: una
respuesta de la Ayuda puede tardar el doble mientras se clasifica.

Un servidor arrancado con un solo lugar sigue sirviendo a la Ayuda; la
clasificación local se niega enseguida (consulta `GET /props`,
`total_slots`) hasta volver a correr `levantar.sh`, en vez de quedar
esperando detrás de la Ayuda.

## Base de conocimiento (F19, 2026-12-02, agente A)

`casos_conocimiento.json` trae 8 documentos de un instituto inventado
(precios, reglamento, horarios, becas, una guía para operadores, costos
internos solo para administradores y el contrato de dos alumnos) y 30
preguntas, cada una con quién pregunta (`cliente`, `cliente:<contacto>`,
`equipo`, `admin`), los documentos que la contestan (`espera`; `[]`: no
debe volver nada) y los que nunca puede recibir (`nunca`).

    PYTHONPATH=. .venv/bin/python ops/llm/evaluar_conocimiento.py staging

Carga los documentos en una cuenta temporal con los pedazos y vectores
reales (EmbeddingGemma si está `EMBEDDINGS_SERVICE_URL`; si no, solo
palabras), busca con `service.search` como cada uno y borra todo al
terminar. Cuenta hit@1, hit@3, los silencios correctos y las fugas, que
tienen que ser 0 (si no, sale con código 1).

| Ronda | Búsqueda | hit@1 | hit@3 | Silencios | Fugas |
|---|---|---|---|---|---|
| local | solo palabras | 19/21 | 20/21 | 2/3 | 0 |
| staging | palabras + EmbeddingGemma | 20/21 | 21/21 | 2/3 | 0 |

- 0,5 s por búsqueda en staging. «Donde queda el instituto» trae primero
  el reglamento y después los horarios.
- El silencio que falla: «cuánto le pagan a los profes» como cliente no
  trae los costos (no los ve), pero trae becas y reglamento por las
  palabras «pagan» y «hora», en vez de nada. El agente igual contesta con
  lo que dicen, que no responde la pregunta.
