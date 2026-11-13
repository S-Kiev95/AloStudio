# EmbeddingGemma 2 completo: imágenes y notas de voz

Medido el 2026-11-13 en staging (`vmi3426238`, 6 vCPU sin GPU), para decidir
cómo sumar audios e imágenes a la búsqueda de F8. Sigue el método de
`embeddinggemma.md` (F9).

## Cómo se midió

- **Modelo:** `google/embeddinggemma-2` completo (texto, imagen y audio),
  `float32`, 2 hilos (como el servicio), con `MemoryMax=5G` y `nice 10`.
- **Notas de voz:** 12 inventadas, leídas por Piper con voz rioplatense
  (`es_AR-daniela-high`), a 16 kHz mono, guardadas en OGG/Opus como las de
  WhatsApp. Once de 4 a 6 segundos y una de 30 segundos con el tema en el
  medio.
- **Imágenes:** 8 dibujadas con PIL: dos comprobantes de transferencia, dos
  facturas, un menú, una entrada y dos dibujos simples (zapato y remera).
- **Consultas:** 9 de texto para los audios y 5 para las imágenes.
- **Referencia:** las mismas consultas contra el *texto* de cada audio, que es
  lo que daría una transcripción perfecta.

Scripts: `scripts/experimentos/multimodal_datos.py` y
`multimodal_medir.py`. Datos crudos: `scripts/experimentos/resultados/multimodal.json`.

## Recursos

| | |
|---|---|
| Carga del modelo | 44 s |
| RAM tras cargar | 3,5 GB |
| RAM pico | 3,7 GB (el de sólo texto: ~2 GB) |
| Nota de voz de 4 a 6 s | 2 a 8 s (mediana ~4 s) |
| Nota de voz de 30 s | 13 s |
| **Imagen** | **20 a 25 s cada una** |

Las imágenes son lo caro: con el presupuesto de visión por defecto (280
tokens por imagen) cada una tarda unos 20 segundos en esta CPU. Sirve para un
trabajo de fondo, no para el momento en que llega el mensaje. No se probó un
presupuesto menor (70 tokens), que la ficha ofrece para bajar ese costo.

## Calidad

| | MRR | Acierto al primer puesto |
|---|---|---|
| Consulta → **audio** (vector del audio) | 0,94 | 8 de 9 |
| Consulta → **texto del audio** (transcripción perfecta) | 1,00 | 9 de 9 |
| Consulta → **imagen** | 1,00 | 5 de 5 |
| Imagen → imagen parecida | — | 2 de 2 (cada comprobante y cada factura encontró a su par) |

Lo que no dice la tabla:

- **El audio largo es el punto débil.** En la nota de 30 segundos el tema
  (pagar en cuotas) está en el medio, entre otras cosas. Con el vector del
  audio quedó a 0,354, más lejos que un audio equivocado (0,315). Con el texto
  quedó segundo, a 0,242.
- **Con audio los márgenes son finos.** Lo correcto cae entre 0,22 y 0,33 y lo
  equivocado empieza en 0,29: no hay umbral que separe. Con el texto, lo
  correcto queda entre 0,16 y 0,24 y lo equivocado empieza en 0,24.
- **Las distancias de audio e imagen están en otra escala** que las de texto
  (más altas). El 0,25 de la búsqueda de texto cortaría casi todos los audios:
  cada modalidad necesita su umbral.

## Límites de esta medición

- **Voz sintética:** es limpia, sin ruido, sin muletillas y sin varias
  personas hablando. Una nota de voz real va a rendir peor, sobre todo para
  el vector del audio.
- **"Transcripción perfecta"** es un techo: un transcriptor real se equivoca.
  Falta medir uno (Whisper local o el de OpenAI) con estos mismos audios.
- **Las imágenes son documentos dibujados**, fáciles de leer. Fotos reales de
  productos, capturas de pantalla o fotos movidas de un comprobante pueden
  rendir distinto.
- **Muestra chica:** 12 audios y 8 imágenes. Alcanza para ver la tendencia,
  no para fijar umbrales.

## Lectura

- **Imágenes: Gemma funciona.** Encontró cada documento por su descripción y
  cada comprobante encontró a su par. El problema es el costo, unos 20 s por
  imagen: tiene que ir en un trabajo de fondo, y conviene medir el
  presupuesto de 70 tokens antes de decidir.
- **Audios: transcribir rinde más que el vector del audio.** Gana en todas
  las consultas, con márgenes más anchos, y sobre todo en el audio largo.
  Además deja texto para leer en la bandeja y para marcar la frase, que el
  vector no da. El vector del audio podría sumar como complemento, no
  reemplazarla.
- **Memoria:** si los audios van por transcripción, alcanza con cargar texto
  e imagen (`audio_config: None`, 440 M parámetros, menos que los 3,7 GB del
  completo). Falta medirlo.
