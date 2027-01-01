# Transcripción: notas de voz e imágenes (F8)

Aprobada por el dueño el 2026-11-30: que el buscador de conversaciones
encuentre también lo que dicen las notas de voz, con un worker que lo haga
en segundo plano.

## Qué hace

- Un **worker aparte** (`arq app.workers.transcription.WorkerSettings`, cola
  `arq:transcription`, un trabajo a la vez) corre cada 2 minutos y pasa a
  texto las notas de voz pendientes, de la más nueva a la más vieja, durante
  hasta 100 s por corrida. Así también procesa, de a poco, las notas viejas.
- Se las pasa al **servicio de voz a texto** (`alostudio-speech`, más abajo)
  si el servidor lo tiene. Si no, usa **faster-whisper** con `large-v3-turbo`
  en int8, en la CPU, con decodificación simple: el modelo se carga cuando hay
  notas y se libera cuando una corrida no encuentra ninguna.
- El texto queda en el adjunto (`attachments.meta.transcribed_text`, el
  campo que la API ya mandaba vacío) y en el mensaje (`messages.transcript`).
  El panel lo muestra debajo del audio y el buscador lo encuentra por
  palabras y por significado; los resultados que salen de una nota de voz
  vienen marcados.
- Una nota que no se puede bajar o leer se intenta 3 veces. Una de más de
  10 minutos no se transcribe.
- Nada sale del servidor: el modelo corre ahí mismo.

## Servicio de voz a texto (Cohere Transcribe 2 Nano)

Elegido por el dueño el 2026-12-31, después de la medición de abajo.

- Es un proceso aparte (`app/speech_service`, solo en `127.0.0.1:8101`) con el
  modelo siempre cargado. Entra audio, sale texto; no guarda nada.
- Lo usan las notas de voz, los audios y videos de la Base de conocimiento y
  las preguntas habladas al Agente y a la Ayuda (el micrófono). Oye dos tramos
  a la vez, así que una pregunta no espera a que termine una grabación larga.
- Se prende con `SPEECH_SERVICE_URL`. Vacía, todo queda como antes: Whisper en
  el worker, y las preguntas habladas en los modelos de afuera.
- Si está apagado o arrancando, las notas quedan para la corrida siguiente sin
  gastar un intento, y las preguntas habladas van a los modelos de afuera, si
  hay. También van ahí si tardan más de 45 s.
- Con él, el micrófono aparece aunque no haya modelos de afuera; las capturas
  de pantalla siguen necesitando uno. Si en la grabación nadie habla, se lo
  dice a la persona.
- Hasta 30 s de audio van enteros al modelo; lo más largo se corta en las
  pausas, con 200 ms de aire a cada lado. Donde nadie habla no llega al
  modelo, que en algunos silencios oye un «Yeah».
- No acepta pistas de vocabulario, como sí hace Whisper: «AloStudio» se corrige
  después (`app/core/media_ai.py`).
- La librería (`onnx-asr`) y el modelo están fijados a una versión: los dos son
  de diciembre de 2026.

### Medición en staging (2026-12-31)

Los mismos audios con los tres modelos, 4 hilos, prioridad baja y los demás
servicios andando. La velocidad, con 6 notas reales (3 min 13 s); los errores,
con 141 frases de 26 voces argentinas de una colección pública:

| Modelo | Velocidad (× tiempo real) | Palabras mal de cada 100 |
|---|---|---|
| Whisper `large-v3-turbo` | 0,2 | 2,8 |
| **Cohere Transcribe 2 Nano** | 2,5 | 4,1 |
| TinyASR | 4,1 | 5,5 |

- **110 notas reales (58 min):** 1,85×, unos 11 s por nota y 9 de cada 10 en
  menos de 41 s. En el uso diario, Whisper andaba entre 0,2 y 0,4×.
- **Notas largas,** cortadas en las pausas: 4,0 palabras mal de cada 100, como
  las cortas. Con el corte que trae la librería (100 ms de silencio y 30 ms de
  aire), 4,4.
- **Preguntas habladas,** con el servidor cargado: 1 a 4 s para 5 s de audio, 4
  a 5 s para 15 s, 7 a 9 s para medio minuto y 13 a 38 s para uno entero.
- **Memoria:** 0,8 GB al arrancar (tarda de 10 a 25 s), 1,5 GB oyendo dos
  audios a la vez y 2 GB con uno de una hora. No baja después de usarlo.
- El detector de voz va con un solo hilo: con más, tarda el triple.
- No se midió en portugués.

## Whisper: medición en la VPS (2026-11-29)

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

5. El servicio de voz a texto (con él, el worker no carga Whisper):

   ```bash
   cp ops/transcription/alostudio-speech.service ~/.config/systemd/user/
   systemctl --user daemon-reload
   systemctl --user enable --now alostudio-speech
   curl -s http://127.0.0.1:8101/health   # {"ok":true,...} cuando terminó de cargar
   ```

   El primer arranque baja el modelo (unos 500 MB) a `~/.cache/huggingface`.
   Recién con ese `ok`, poner `SPEECH_SERVICE_URL=http://127.0.0.1:8101` en el
   `.env` y reiniciar el backend y el worker de transcripción. En staging no
   está en el `.env` sino en un archivo de cada una de esas dos unidades
   (`~/.config/systemd/user/<unidad>.service.d/voz-a-texto.conf`).

   **Volver atrás:** sacar esa variable, reiniciar los dos y
   `systemctl --user disable --now alostudio-speech`.

Ajustes opcionales del `.env`: `TRANSCRIPTION_MODEL` (el de Whisper, por
defecto `large-v3-turbo`) y `TRANSCRIPTION_THREADS` (para los dos, por defecto
4; en CTC, con 4 núcleos, conviene dejarlo en 2 o 3).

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
OCR (Tesseract, en el servidor) y audios y videos con el servicio de voz a
texto, o con Whisper si no está, minuto a minuto. Se encola al subir el archivo y una corrida cada 2 minutos toma el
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
  pasa, antes de llenar la memoria). Una hora le lleva al servicio unos 35
  minutos. El trabajo tiene 2 h de tope, y a la velocidad que Whisper da en el
  uso diario una hora no entra.
- Un archivo que deja al worker colgado o lo tumba no se reintenta solo: a
  los 150 minutos en «procesando» queda con error y «Volver a leer».

## Trampas

- faster-whisper 1.2.1 trae una función para leer audio que no anda con
  PyAV 15 o más nuevo (`metadata_errors`), y la voz necesita PyAV nuevo: por
  eso el worker lee el audio con su propia función (`decode_audio`).
- Sin el worker andando no se transcribe nada; el resto de la app no cambia.
- Si cambia el código del servicio de voz a texto o su librería, reiniciar
  también `alostudio-speech`: corre aparte del backend y de los workers.
