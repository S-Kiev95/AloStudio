# Gastos: barra lateral y desglose más profundo (2026-12-01)

Encargo: `ENCARGO.gastos-sidebar.md`. Lo hizo Carbon (Antigravity, Gemini 4
Carbon) hasta quedarse sin cuota de Gemini y de Opus; las pruebas y este
resumen los terminó Claude, que revisó todo.

## Qué cambió

- **Gastos sale de Estadísticas** y tiene entrada propia en la barra lateral
  (`nav.ts`, solo administradores), con un **ícono de moneda animado**
  (`CoinIcon` en `app-icons.tsx`, mismo estilo que los demás, respeta
  `prefers-reduced-motion`; también en `/dev/iconos`). Ruta nueva
  `/accounts/{id}/costs`; la vieja `/publications/analytics/costs` redirige.
  Los avisos de tope por correo y push llevan a la ruta nueva.
- **WhatsApp / Meta:** por plantilla (`by_template`), por categoría, por tipo
  de cobro (`by_pricing_type`), por número, por país, por campaña y por día.
- **IA:** por uso (`by_purpose`: agente, IA de clientes, Ayuda «?», resumen
  de llamadas, voz, Instagram, Help Center, escritura, diseño de correos,
  Jev/clasificación, transcripción…), por proveedor y modelo (`by_provider`:
  OpenAI, Gemini, Groq/NVIDIA, local) y por día.
- **Mes anterior** al lado para comparar.
- Las previsiones de gasto (F18) siguen junto a cada tope.

## Usos que ahora se registran (antes no se veían)

- **Modelos gratuitos** (Groq/NVIDIA y el local de la VPS): cada respuesta
  queda con sus tokens y costo 0 (`local_llm.py`), con el proveedor en
  `pricing_type`.
- **Fotos y audios** que la Ayuda y el Agente pasan a texto (`media_ai.py`),
  incluido Whisper de Groq.
- **Jev / clasificación** (F10, `decisions/`).
- **Voz con Gemini** (`app/voice/bot.py`, `calls/voice.py`) y
  **transcripción de notas de voz** (F8), con los segundos de audio
  (columna nueva `usage_records.audio_seconds`).
- **Plantillas de WhatsApp** enviadas, para el desglose por plantilla.
- Migración `c7e9a1b3d5f2` (sobre `a3c5e7f9b1d4`).

## Probado

- Backend: 650 pruebas (unitarias, gastos, facturación, previsiones, chat del
  agente) en verde. Dos pruebas de Carbon tenían errores (una usaba funciones
  que no existen en el mailer y el push, otra no esperaba el modelo en los
  tiempos del modelo local): corregidas.
- Panel: 229 pruebas (Gastos, barra lateral, íconos, reportes,
  publicaciones, CRM), tipos y eslint.

## Falta / a tener en cuenta

- No se vio en el navegador todavía: hay que pasarlo a develop y mirarlo en
  staging.
- El proveedor de IA se guarda en `pricing_type`, una columna pensada para
  WhatsApp: funciona, pero conviene una columna propia más adelante.
- `app/domains/usage/` es del agente A (F6): ver la nota en
  `PENDIENTES-POR-FASE.md`.
