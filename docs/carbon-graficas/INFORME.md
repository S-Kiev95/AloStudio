# Informe de rediseño de gráficas, barras y mapas de calor (`feat/graficas`)

## 1. Resumen del cambio

Se reemplazaron todas las barras planas, medidores sueltos, textos de variación huérfanos y celdas opacas del panel por un **lenguaje visual único de vidrio cobalto** alineado con `docs/design-neon/DESIGN.md` (*The Hand-Bent Neon Room*):

- **Tokens dedicados en `frontend/app/globals.css`** (`--chart-*` y `--heatmap-*` tanto en `:root` diurno como en `.dark` nocturno), sin depender de modificadores de opacidad de Tailwind (`bg-x/20`, `border-x/30`) sobre variables CSS.
- **Superficies de vidrio apagado y corriente cobalto donde importa**:
  - Rieles hundidos (`.chart-track`) con borde interior de `1px` para barras horizontales, medidores de tope, días en cero y estados vacíos.
  - Barras verticales (`.chart-bar`) con degradado cobalto translúcido, tapa superior luminosa, resaltado del **valor máximo** (`data-peak="true"`), contorno cobalto para el **día de hoy** (`data-today="true"`), guía vertical discreta y encendido activo al pasar el mouse o enfocar con teclado.
  - Grilla horizontal punteada discreta (`.chart-grid-line`), línea de piso firme (`.chart-baseline`), escala numérica en eje Y y etiquetas legibles en eje X con números tabulares (`tabular-nums` en Geologica; sin usar Tilt Neon ni Neonderthaw en datos, y sin usar naranja electrodo fuera de acciones de IA).
  - Animación de entrada única de `360ms` (`cubic-bezier(0.16, 1, 0.3, 1)`), desactivada por completo bajo `prefers-reduced-motion: reduce`.
- **Ninguna dependencia nueva instalada**: todo se resolvió con React, SVG y CSS propios del proyecto.

---

## 2. Dónde se cambió cada pieza

### Primitivas y sistema base

| Archivo | Qué se hizo |
|---|---|
| `frontend/app/globals.css` | Variables `--chart-*` y `--heatmap-*` para modo claro (`:root`) y oscuro (`.dark`), clases `.chart-bar`, `.chart-hbar`, `.chart-meter-fill`, `.chart-track`, `.delta-pill-*` y `.heatmap-cell`, keyframes de entrada única y soporte de `prefers-reduced-motion: reduce`. |
| `frontend/components/ui/chart-primitives.tsx` | Nuevo módulo compartido con `DeltaBadge`, `SignedDeltaBadge`, `KpiCard` (con barra de proporción opcional), `HorizontalBarList` (con resaltado del líder y tooltip accesible), `UsageMeter` (con marca de aviso al 80 %), `ChartSkeleton` y `ChartEmptyState`. |
| `frontend/components/ui/chart-primitives.test.tsx` | Tests unitarios de `DeltaBadge` (`sin período previo`, `sin cambios`, inversión semántica `lowerIsBetter`), `HorizontalBarList` (pico + tooltip por foco), `UsageMeter` y `KpiCard`. |
| `frontend/lib/i18n/messages/{es,en,pt,fr,de,ja,ko}/reports.ts` | Claves `reports.chart.{peak,today,average,total}` y `reports.heatmap.{less,more,peakHour}` en los 7 idiomas. |
| `frontend/lib/i18n/messages/{es,en,pt,fr,de,ja,ko}/usage.ts` | Claves `usage.byDay` y `usage.limitAlertAt` en los 7 idiomas. |

### Gráficas, tarjetas, barras y medidores por pantalla

| Archivo | Qué se hizo |
|---|---|
| `frontend/components/reports/metric-chart.tsx` (+ `.test.tsx`) | Eje Y con máximo/medio/cero, grilla punteada, leyenda compacta (`Máx.`, `Prom.`, `Hoy`), resaltado de máximo y día actual, ranura de vidrio apagado para días en `0`, navegación por teclado (`←` `→` `Home` `End` `Esc` con `tabIndex` rotativo) y tooltip flotante `.glass-dialog` anclado a la barra. |
| `frontend/components/reports/traffic-heatmap.tsx` (+ `.test.tsx`) | Escala cobalto de 5 niveles (`data-level="0".."4"`), iluminación de hora pico (`data-peak="true"`), resumen de pico + leyenda `Menos → Más`, eliminación del fondo opaco `bg-surface` que chocaba con `.glass-card`, ajuste fluido sin desborde horizontal en escritorio ni celular, y navegación 2D por teclado con tooltip accesible. |
| `frontend/components/reports/summary-cards.tsx` | Migrado a `KpiCard` + `DeltaBadge`: pastillas semánticas esmeralda/rosa con flecha `↑`/`↓`, pastilla neutra para `sin cambios` y chip hundido con borde punteado para `sin período previo`. Fila superior de 4 conteos y fila inferior equilibrada de 3 tiempos promedio; evita marcar `-100%` cuando una duración actual no tuvo muestras (`—`). |
| `frontend/components/overview/account-overview.tsx` | Inicio (`/`): esqueletos `SummaryCardsSkeleton` y `ChartSkeleton` alineados a la geometría real y tarjeta «Conversaciones, últimos 7 días» con la nueva `MetricChart`. |
| `frontend/components/reports/reports-view.tsx` | Reportes: instantánea en vivo sobre `KpiCard`, esqueletos cuidados de carga para métricas, evolución y mapa de calor. |
| `frontend/components/reports/bot-metrics-cards.tsx` | Migrado a `KpiCard` con barras de tasa integradas en «Tasa de resolución» y «Tasa de derivación». |
| `frontend/components/reports/summary-table.tsx` | Barra proporcional cobalto junto al conteo de conversaciones por agente/equipo/bandeja/etiqueta/anuncio y contenedor `w-0 min-w-full overflow-x-auto` para evitar desborde móvil. |
| `frontend/components/conversations/inbox-reports-view.tsx` | Bandeja → Reportes: tarjetas unificadas en `KpiCard` (con barra de disponibilidad en «Agentes conectados»), `ChartSkeleton` y nueva `MetricChart`. |
| `frontend/components/publications/analytics-view.tsx` | Estadísticas → Publicaciones: tarjetas de totales en `KpiCard`, variación de seguidores con `SignedDeltaBadge`, esqueletos de carga y serie diaria por canal con la nueva `MetricChart`. |
| `frontend/components/publications/channel-insights.tsx` | Desgloses de vistas por superficie, fuentes de tráfico de YouTube, toques en botones y las 4 dimensiones de público (`país`, `ciudad`, `edad`, `género`) unificados sobre `HorizontalBarList`. |
| `frontend/components/closing/closing-report-card.tsx` | Motivos de cierre migrado a `HorizontalBarList` y `ChartEmptyState`, resaltando el motivo principal y diferenciando «Solo con nota» en tono neutro. |
| `frontend/components/lifecycle/lifecycle-report-card.tsx` | Etapas de los contactos migrado a `HorizontalBarList`, manteniendo las etapas perdidas (`kind === "lost"`) en vidrio humo apagado. |
| `frontend/components/settings/csat/csat-view.tsx` | Ajustes → CSAT: métricas sobre `KpiCard` (con barras en tasa de respuesta y promedio sobre 5) y distribución de `5 ★` a `1 ★` sobre `HorizontalBarList` con semántica visual por calificación. |
| `frontend/components/billing/billing-view.tsx` | Ajustes → Facturación: consumo mensual de IA del plan migrado a `UsageMeter` con marca de aviso al 80 % y porcentaje tabular explícito. |
| `frontend/components/usage/limit-editor.tsx` | Estadísticas → Gastos: topes mensuales de WhatsApp e IA migrados a `UsageMeter` con marca de referencia al 80 %. |
| `frontend/components/usage/costs-view.tsx` | Tarjetas superiores en `KpiCard`, gráfica diaria `MetricChart` cuando existen costos diarios (`whatsapp.by_day`) y barras proporcionales de participación de costo por número, categoría, país y uso de IA. |
| `frontend/components/campaigns/campaign-analytics-panel.tsx` | Campañas: métricas de audiencia y embudo de entrega (`Enviados`, `Entregados`, `Leídos`, `Fallidos`) sobre `KpiCard` con barras de tasa. |
| `frontend/components/whatsapp/broadcasts-panel.tsx` | Difusiones de WhatsApp: tarjetas de resultados con cifras tabulares y barras proporcionales de entrega/lectura/fallo. |

---

## 3. Qué se probó

1. **Chequeo estático y tipos (incluyendo paridad de los 7 idiomas)**:
   - `npx tsc --noEmit` → **OK** (0 errores).
   - `npx eslint` sobre todos los archivos creados y modificados → **OK** (0 errores, 0 advertencias).
2. **Suite completa de tests unitarios y de integración**:
   - `npx vitest run` → **145 archivos aprobados / 680 tests aprobados** (0 fallos).
3. **Verificación real en navegador local (`127.0.0.1:3000` + backend `127.0.0.1:8000` + Postgres `127.0.0.1:5433` + Redis `127.0.0.1:6380`)**:
   - Comprobación con `getComputedStyle` en Chromium de que los degradados (`linear-gradient`), sombras interiores y fondos translúcidos se aplican efectivamente tanto en `.dark` como en `:root` claro.
   - Detección y corrección en navegador del desplazamiento de tooltips dentro de tarjetas con `backdrop-filter` (`.glass-card` actúa como *containing block* para `position: fixed`; se resolvió posicionando cada tooltip de forma relativa al contenedor de la gráfica).
   - Verificación automática de `document.documentElement.scrollWidth <= document.documentElement.clientWidth` en escritorio (`1440×960`, oscuro y claro) y celular (`390×844`): **cero scroll horizontal en todas las pantallas**.
4. **Capturas comparativas guardadas en `docs/carbon-graficas/`**:
   - **Antes**: `antes-{inicio,reportes,bandeja-reportes,publicaciones,gastos,csat}-{oscuro,claro,celular}.png` y `antes-facturacion-{oscuro,claro}.png`.
   - **Después**: `despues-{inicio,reportes,bandeja-reportes,publicaciones,gastos,csat}-{oscuro,claro,celular}.png`, `despues-facturacion-{oscuro,claro}.png` y `despues-inicio-tooltip-oscuro.png` (mostrando barra activa encendida y tooltip).

---

## 4. Qué quedó pendiente / observaciones

- **Sin dependencias externas sugeridas ni pendientes bloqueantes**: para las series diarias, distribuciones horizontales, medidores de tope y mapas de calor horarios del panel no hace falta sumar librerías de terceros (`recharts`, `chart.js`, `d3`).
- **Alcance respetado**: no se modificaron endpoints, consultas ni modelos del backend. En la pantalla de Gastos, la evolución diaria de WhatsApp (`whatsapp.by_day`) se dibuja automáticamente cuando Meta devuelve desglose diario y se omite limpiamente cuando el arreglo viene vacío.
