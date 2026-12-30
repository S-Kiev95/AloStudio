# Búsqueda del Centro de ayuda: un vector por sección

Medido el 2026-12-29 con el código de la app y OpenAI de verdad
(`text-embedding-3-small`).

## Qué cambió

- **Antes:** al guardar un artículo, gpt-4o generaba palabras de búsqueda y se
  guardaba un vector por cada una.
- **Ahora:** se guarda un vector por cada sección del artículo. Se corta en cada
  título y, si una sección es larga, cada 500 caracteres. Cada sección se
  vectoriza con el título del artículo adelante.

La búsqueda compara la pregunta con todas las secciones del portal. Un artículo
está tan cerca como su sección más cercana.

## Resultado

Cuántas veces el artículo correcto salió primero y, entre paréntesis, cuántas
salió entre los tres primeros:

| Preguntas | Antes | Ahora |
|---|---|---|
| Artículos largos: la respuesta está en una sección (64) | 73,4 % (96,9 %) | **90,6 %** (98,4 %) |
| Artículos cortos (64) | **90,6 %** (96,9 %) | 82,8 % (96,9 %) |
| Manual de AloStudio, las de noviembre (51) | 74,5 % (84,3 %) | **82,4 %** (94,1 %) |
| En otro idioma que el artículo (16) | 93,8 % (100 %) | 93,8 % (93,8 %) |
| **Todas (195)** | 81,0 % (93,8 %) | **86,2 %** (96,4 %) |

- **En los artículos largos la mejora es clara:** 14 preguntas pasaron a acertar
  y 3 dejaron de hacerlo.
- **En lo demás no se puede asegurar una diferencia.** En los cortos ganó 2 y
  perdió 7; en el manual ganó 5 y perdió 1. Con tan pocas preguntas, las dos
  cosas pueden ser azar.
- **Las secciones del artículo largo ahora compiten con los cortos:** en 4 de las
  11 preguntas que fallan en los cortos, el que sale primero es el largo.
- **Lo de antes cambiaba cada vez que se indexaba**, porque gpt-4o no genera
  siempre las mismas palabras. Con otra tanda acertaba el 76,6 % en los ocho
  negocios, en lugar del 82,0 %. En el manual dio 62,7 % en noviembre y 74,5 %
  ahora. Lo nuevo dio las mismas respuestas en cuatro corridas.

| | Antes | Ahora |
|---|---|---|
| Indexar los 95 artículos | USD 0,137 | USD 0,0003 |
| Pedidos a OpenAI por artículo | unos 10 | 1 |
| Vectores guardados | 872 | 163 |
| Buscar entre 10.000 vectores de un portal, sin contar a OpenAI | 87 ms | 86 ms |

### Por negocio

Acierto en el primer resultado, con 16 preguntas cada uno (una pregunta son 6
puntos):

| Negocio | Idioma | Antes | Ahora |
|---|---|---|---|
| Restaurante | español | 68,8 % | 87,5 % |
| Alquileres | español | 81,2 % | 87,5 % |
| Dentista | inglés | 87,5 % | 93,8 % |
| Posada | portugués | 100 % | 93,8 % |
| Gimnasio | francés | 87,5 % | 81,2 % |
| Bicicletas eléctricas | alemán | 75,0 % | 87,5 % |
| Cuchillos | japonés | 81,2 % | 93,8 % |
| Clases por internet | coreano | 75,0 % | 68,8 % |

## Por qué por secciones

Con el artículo entero en un solo vector, los temas de un artículo largo se
mezclan:

| Qué se guarda | Artículo corto | Una sección de un artículo largo |
|---|---|---|
| Palabras de gpt-4o | 90,6 % | 73,4 % |
| El artículo entero | 87,5 % | 46,9 % |
| Un vector por sección | 82,8 % | **90,6 %** |

- **Tamaño de la sección:** de 300 a 700 caracteres da lo mismo; con 1.000 ya es
  peor.
- **Artículos largos sin títulos:** al cortar cada 500 caracteres acierta el
  80,5 % de las preguntas de los ocho negocios, y el 79,7 % si el texto es un
  solo bloque sin renglones.

## Cómo se midió

- **Artículos:** los 23 del manual de AloStudio que se usaron en
  [embeddinggemma.md](embeddinggemma.md), y ocho negocios inventados con ocho
  artículos cortos y uno largo cada uno, en los siete idiomas del panel
  (`scripts/experimentos/busqueda_articulos_datos.py`).
- **Preguntas:** escritas antes de medir, como las haría un cliente y tratando de
  no repetir las palabras del artículo.
- **Antes** es la app en `71cef1eb`. **Ahora**, la de este cambio. Las dos
  corrieron con el mismo script.
- La otra tanda de palabras, el artículo entero, los otros tamaños y los
  artículos sin títulos se calcularon aparte, con los mismos modelos y la misma
  distancia.

**Límites:**

- Los artículos de los negocios y sus preguntas los escribí yo. Todavía no hay
  artículos reales con los que comparar.
- Mide la búsqueda con OpenAI. El modelo local, con el que leen CTC y las cuentas
  de staging que se pasaron en noviembre, sigue guardando un solo vector por
  artículo. Es probable que tenga el mismo problema con los artículos largos:
  falta medirlo.

## Cómo repetirlo

Con una base que tenga las migraciones al día y `OPENAI_API_KEY` en el `.env`,
desde la raíz del repositorio:

```bash
PYTHONPATH=. python scripts/experimentos/busqueda_articulos_medir.py salida.json
```

Tarda menos de un minuto, cuesta menos de un centavo de dólar y no deja nada en
la base.
