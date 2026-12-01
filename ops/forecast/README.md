# Previsiones con TimesFM 2.5 (F18)

Qué hace: cada noche (06:13 UTC, 03:13 en Uruguay) el worker predice, por
cuenta, las conversaciones de los próximos 14 días y, si la cuenta tiene
movimiento, las de cada hora de la próxima semana; y, por cada canal de
redes, el alcance, las vistas, las cuentas que interactuaron y los
seguidores ganados de cada día de las próximas dos semanas; y lo que cuestan
WhatsApp e IA cada día hasta fin de mes. El panel las muestra como una banda
(lo más probable y el rango donde cae 8 de cada 10 veces): las
conversaciones en **Inicio** y **Reportes**, las redes en la gráfica de cada
canal de **Estadísticas**, y el gasto en **Gastos** como «a este ritmo, fin
de mes: ~X» y el día en que llegaría al tope (solo administradores).

Un canal de redes que dejó de informar (desconectado) más de dos días además
del atraso normal no se predice: la gráfica dice que dejó de informar.

## Cómo decide qué mostrar

- **Historia:** hace falta al menos 4 semanas desde la primera conversación
  (o desde el primer día que la red informó la cifra).
- **Volumen:** al menos 14 en los últimos 28 días para la previsión por día
  (conversaciones, o la cifra del canal), y 140 conversaciones (5 por día)
  para la de cada hora.
- **Que sirva:** antes de mostrarla se prueba con el pasado reciente (se
  corta la historia dos semanas antes, se predice y se compara con lo que
  pasó) contra repetir la misma semana anterior. Solo se muestra si le gana.
- **Que esté al día:** una previsión de hace más de 3 días no se muestra.
- **Redes:** las redes informan un día uno o dos días después; la previsión
  de un canal empieza en el primer día que todavía no informaron. Un canal
  al que le faltan más de 7 días en las últimas 4 semanas (no corrió el
  resumen diario) no se predice.

## Aciertos

Cada noche, cada previsión por día anota lo que predice para el día
siguiente. Cuando ese día se conoce, se mide sobre las últimas 4 semanas
cuántos días cayó lo real dentro de la banda y el error medio de la
previsión y de repetir la semana anterior. Aparece debajo de la gráfica con
al menos 7 días medidos.

## Modelo y licencia

- `google/timesfm-2.5-200m-pytorch`, pesos **Apache-2.0** (model card
  verificado el 2026-11-30); paquete `timesfm` 3.0.2, código Apache-2.0.
- Corre en CPU, sin GPU. No sale ningún dato del servidor.

## Instalar

```bash
cd ~/AloStudio
bash ops/forecast/instalar.sh      # .venv-forecast + pesos + prueba
# Agregar al .env la línea que imprime (FORECAST_PYTHON=...) y, en Uruguay,
# FORECAST_DEFAULT_TIMEZONE=America/Montevideo; reiniciar backend y worker.
```

**Zona horaria:** los días son los de la cuenta (su zona, o la de la mayoría
de sus bandejas). Si la cuenta no eligió ninguna y sus bandejas están en UTC
(como CTC), se usa `FORECAST_DEFAULT_TIMEZONE`; sin ella, UTC, y en Uruguay
cada día empezaría a las 21:00.

Para calcular ya, sin esperar a la noche:

```bash
.venv/bin/python -m app.domains.forecasts.cli            # todas las cuentas
.venv/bin/python -m app.domains.forecasts.cli --cuenta 1 # una cuenta
```

## Recursos (medido en staging el 2026-11-30)

- No hay un servicio prendido: el worker arranca un proceso que carga el
  modelo, predice y termina, así la memoria vuelve al servidor.
- Pico de **~2 GB** de RAM, 2 hilos de CPU, prioridad baja (`nice 10`).
- Cargar el modelo: ~25–40 s. Dos cuentas con su prueba: ~4 s más. Una
  serie por hora (6 semanas, 168 h de horizonte): ~2 s.
- En CTC (8 GB) entra si no coincide con el modelo local de Ayuda (Qwen,
  ~4,5 GB): por eso corre de madrugada.

## Planes (multitenant)

Es función de los planes Pro y Max: en Polar, la metadata del producto
lleva `forecasts: true`. En una instalación de un solo cliente (CTC) está
incluida siempre.
