# Transcripción: notas de voz e imágenes (F8)

Aprobada por el dueño el 2026-11-30: que el buscador de conversaciones
encuentre también lo que dicen las notas de voz, con un worker que lo haga
en segundo plano.

## Qué hace

- Un **worker aparte** (`arq app.workers.transcription.WorkerSettings`, cola
  `arq:transcription`, un trabajo a la vez) corre cada 2 minutos y pasa a
  texto las notas de voz pendientes, de la más nueva a la más vieja, durante
  hasta 100 s por corrida. Así también procesa, de a poco, las notas viejas.
- Usa **faster-whisper** con `large-v3-turbo` en int8, en la CPU, con
  decodificación simple. El modelo se carga cuando hay notas y se libera
  cuando una corrida no encuentra ninguna.
- El texto queda en el adjunto (`attachments.meta.transcribed_text`, el
  campo que la API ya mandaba vacío) y en el mensaje (`messages.transcript`).
  El panel lo muestra debajo del audio y el buscador lo encuentra por
  palabras y por significado; los resultados que salen de una nota de voz
  vienen marcados.
- Una nota que no se puede bajar o leer se intenta 3 veces. Una de más de
  10 minutos no se transcribe.
- Nada sale del servidor: el modelo corre ahí mismo.

## Medición en la VPS (2026-11-29)

12 notas de voz reales del servidor de pruebas (5 min 38 s en total, de 7 a
62 s), int8, 4 hilos, con los demás servicios andando:

| Modelo | Decodificación | Velocidad (× tiempo real) | Memoria |
|---|---|---|---|
| small | beam 5 | 0,6 | 791 MB |
| small | beam 1 | 1,3 | 664 MB |
| large-v3-turbo | beam 5 | 0,5 | 1,66 GB |
| large-v3-turbo | beam 1 | 0,7 | 1,66 GB |

`large-v3-turbo` entiende bien el rioplatense («mirá», «querés», «dale»);
`small` se equivoca en esas palabras. Con beam 1 turbo sale casi igual que
con beam 5 y es un 35 % más rápido. Una nota de 20 s tarda unos 30 s: sirve
como trabajo de fondo, no para mostrar el texto al instante. CTC recibió 12
notas de voz en 30 días.

## Puesta en marcha en un servidor

1. Migración (agrega la columna `messages.transcript` y sus dos índices,
   creados sin bloquear):

   ```bash
   cd ~/AloStudio && .venv/bin/alembic upgrade head
   ```

2. Dependencias del grupo `transcription`, sin sacar las que ya estén
   (la voz, por ejemplo):

   ```bash
   cd ~/AloStudio && ~/.local/bin/uv sync --no-dev --inexact --group transcription
   ```

3. Instalar y arrancar la unidad:

   ```bash
   cp ops/transcription/alostudio-transcription.service ~/.config/systemd/user/
   systemctl --user daemon-reload
   systemctl --user enable --now alostudio-transcription
   ```

   La primera corrida con notas pendientes descarga el modelo (1,6 GB) a
   `~/.cache/huggingface`.

4. Revisar `~/logs/transcription.log`: cada corrida termina con
   `{'transcribed': N}` (arq solo muestra advertencias y errores de la app,
   no sus mensajes informativos). La primera con notas pendientes tarda un
   minuto más: baja el modelo. Para ver el avance en la base:

   ```sql
   select count(*) filter (where meta ? 'transcribed_text') as hechas,
          count(*) filter (where meta->'transcription'->>'status' = 'failed') as fallidas,
          count(*) as total
   from attachments where file_type = 1;
   ```

Ajustes opcionales del `.env`: `TRANSCRIPTION_MODEL` (por defecto
`large-v3-turbo`) y `TRANSCRIPTION_THREADS` (por defecto 4; en CTC, con 4
núcleos, conviene dejarlo en 2 o 3).

## Texto de las imágenes de los chats (F8)

Elegido por el dueño el 2026-12-04: OCR con Tesseract, el mismo de la Base
de conocimiento, en vez de Gemma completo (que encuentra fotos por lo que
muestran pero tarda ~20 s por imagen y pide 1,5 a 2 GB más de RAM;
`docs/experimentos/embeddinggemma-multimodal.md`).

- El mismo worker corre `read_images_task` cada 2 minutos: lee las imágenes
  pendientes de los chats (las que llegan y las que se mandan), de la más
  nueva a la más vieja, durante hasta 60 s por corrida.
- El texto queda en el adjunto (`attachments.meta.transcribed_text`, `""`
  si la imagen no tiene texto) y en el mensaje (`messages.image_text`,
  migración `c4e6a8b0d2f5`, con sus dos índices). El buscador lo lee por
  palabras y por significado y marca esos resultados con «Imagen». La API
  no lo manda y el panel no muestra nada nuevo.
- **Solo lo que Tesseract lee con seguridad** (confianza 60 o más), y solo
  si hay al menos 3 palabras de 3 letras o más. Las fotos sin texto y los
  stickers dan ruido que no pasa ese filtro.
- Gastos lo cuenta como «Texto de imágenes de los chats», sin costo.
- Borrar un mensaje borra también lo leído (transcripción y texto de
  imágenes) y su vector, para que el buscador no lo encuentre más.
- Sin Tesseract la tarea no toca nada; al instalarlo lee todo lo pendiente.

**Medición en staging (2026-12-04),** las 51 imágenes de los chats: 1,6 s
en promedio por imagen y 9 s la más lenta (4 hilos compartidos, `nice 10`).
Capturas y comprobantes dan decenas de palabras seguras; las fotos sin
texto y los stickers, ninguna o una o dos que el filtro descarta. CTC tiene
42 imágenes en total.

Para ver el avance en la base:

```sql
select count(*) filter (where meta ? 'transcribed_text') as leidas,
       count(*) filter (where meta->>'transcribed_text' <> '') as con_texto,
       count(*) filter (where meta->'transcription'->>'status' = 'failed') as fallidas,
       count(*) as total
from attachments where file_type = 0;
```

## Base de conocimiento (F19, paso 4)

El mismo worker lee los archivos pesados de la Base de conocimiento de cada
cuenta (`process_knowledge_media_task`): imágenes y páginas escaneadas con
OCR (Tesseract, en el servidor) y audios y videos con Whisper, minuto a
minuto. Se encola al subir el archivo y una corrida cada 2 minutos toma el
pendiente más viejo; un PDF con páginas escaneadas pasa del worker principal
a este. Comparte el turno con las notas de voz (un trabajo a la vez).

- Instalar el OCR una vez, con sudo:

  ```bash
  sudo apt install -y tesseract-ocr tesseract-ocr-spa
  tesseract --list-langs   # tiene que aparecer spa
  ```

  Sin él, las imágenes fallan con un aviso y los PDF guardan solo sus
  páginas con texto, diciendo cuáles faltaron. Al instalarlo, «Volver a
  leer» en el panel las lee.
- Audios y videos: hasta 100 MB y 60 minutos (se corta al decodificar si se
  pasa, antes de llenar la memoria). A ~0,7× tiempo real, una hora tarda
  ~1,5 h; el trabajo tiene 2 h de tope.
- Un archivo que deja al worker colgado o lo tumba no se reintenta solo: a
  los 150 minutos en «procesando» queda con error y «Volver a leer».

## Trampas

- faster-whisper 1.2.1 trae una función para leer audio que no anda con
  PyAV 15 o más nuevo (`metadata_errors`), y la voz necesita PyAV nuevo: por
  eso el worker lee el audio con su propia función (`decode_audio`).
- Sin el worker andando no se transcribe nada; el resto de la app no cambia.
