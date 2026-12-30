/**
 * Texts of the public site (`/` and `/precios`), Spanish source.
 *
 * Kept out of `messages/` on purpose: those travel to the browser on every
 * screen of the panel, while these are only read by server components
 * (`landingText`), which hand each client component just its own texts.
 * The other languages must have the same shape, list lengths included.
 */
export const es = {
  meta: {
    title:
      "AloStudio · Atención al cliente, redes sociales, CRM e IA en un solo panel",
    description:
      "Reuní WhatsApp, Instagram, Messenger, correo y chat web en una sola bandeja, programá publicaciones en tus redes, gestioná tu CRM y sumá IA entrenada con tu base de conocimiento.",
    ogTitle: "AloStudio · Atención al cliente, redes sociales, CRM e IA",
    ogDescription:
      "Bandeja unificada con WhatsApp Cloud API en coexistencia, IA de chat y voz, CRM con agenda y cobranzas, publicación en redes, encuestas, formularios y conector MCP.",
    twitterDescription:
      "Un solo panel para atender a tus clientes, publicar en tus redes y trabajar con IA sobre la información de tu negocio.",
  },
  chrome: {
    nav: {
      features: "Funciones",
      how: "Cómo funciona",
      pricing: "Precios",
      about: "Nosotros",
      faq: "Preguntas",
    },
    navLabel: "Navegación principal",
    openMenu: "Abrir menú",
    closeMenu: "Cerrar menú",
    home: "AloStudio — Inicio",
    login: "Iniciar sesión",
    signup: "Crear cuenta",
    about:
      "Atención al cliente, redes sociales, CRM e inteligencia artificial en un solo panel para equipos y negocios. Cada negocio conecta únicamente sus propias cuentas.",
    operator: "Responsable:",
    product: "Producto",
    plansAndPricing: "Planes y precios",
    legal: "Legal y datos",
    legalLabel: "Enlaces legales",
    privacy: "Política de privacidad",
    terms: "Términos del servicio",
    deletion: "Eliminación de datos",
    /** Only shown outside Spanish: the legal pages exist in Spanish alone. */
    legalNote: "Las páginas legales están en español.",
  },
  hero: {
    text: "AloStudio reúne WhatsApp, Instagram, Messenger, correo y chat web en la misma bandeja, programa tus publicaciones en redes y suma IA que responde chats y llamadas con los documentos reales de tu negocio.",
    pricing: "Ver precios",
    note: "30 días de prueba gratis en Basic y Pro · 5 usuarios incluidos en todos los planes",
    devices:
      "AloStudio en una laptop y en un celular: la bandeja de conversaciones, el inicio y el CRM",
  },
  highlights: [
    { label: "5 usuarios incluidos", detail: "En Basic, Pro y Max" },
    { label: "WhatsApp Cloud API", detail: "Coexistencia por QR y llamadas" },
    { label: "Base de conocimiento", detail: "Docs, OCR, audio y video" },
    { label: "Conector MCP y OAuth", detail: "Claude, ChatGPT, Codex y más" },
  ],
  features: {
    title: "Herramientas reales para operar todos los días",
    text: "Cada módulo comparte contactos, historial y permisos para que tu equipo deje de saltar entre cinco pestañas distintas.",
    modules: "Módulos",
    blocks: {
      bandeja: {
        name: "Bandeja unificada",
        short: "Bandeja unificada",
        title: "Todos tus mensajes en el mismo lugar, sin perder el ritmo",
        summary:
          "WhatsApp Cloud API (incluso con coexistencia por QR para seguir usando la app de WhatsApp Business en el celular), Instagram, Facebook Messenger, correo, chat web, Telegram, SMS y API llegan a una sola bandeja para todo el equipo.",
        bullets: [
          "Equipos, reparto automático, etiquetas, prioridades, notas privadas, respuestas rápidas y notas de cierre.",
          "Mensajes programados dentro de cada chat y plantillas de WhatsApp con imagen, video o documento.",
          "Mensajes especiales de Instagram: respuestas rápidas, botones, tarjetas, reacciones y respuestas a historias.",
          "Búsqueda en el historial por palabras y significado, incluyendo notas de voz transcritas y texto en imágenes (OCR).",
        ],
      },
      ia: {
        name: "Inteligencia artificial y Base de conocimiento",
        short: "IA y conocimiento",
        title:
          "IA que atiende chats y llamadas usando la documentación de tu negocio",
        summary:
          "Activá bots de IA en modo sombra (proponen la respuesta para que tu equipo apruebe) o en vivo para responder, agendar citas, cargar datos en el CRM y derivar a una persona con resumen.",
        bullets: [
          "Llamadas de WhatsApp desde el navegador (recibir y llamar con permiso), grabación opcional, resumen y agente de IA de voz.",
          "Base de conocimiento por cuenta: subí PDF, Word, PowerPoint, Excel, CSV, HTML, imágenes (OCR), audios y videos, con permisos por cliente y por equipo y registro de cada consulta.",
          "Botón de ayuda de IA al escribir (corrige, cambia tono, acorta, traduce o resume la conversación) y Agente de IA en el panel para redactar y programar publicaciones.",
          "Control real de gasto: cada plan incluye tope mensual de IA y podés sumar créditos prepagos que no vencen.",
        ],
      },
      crm: {
        name: "CRM, agenda y cobranzas",
        short: "CRM y cobranzas",
        title: "Seguí cada cliente desde la primera consulta hasta el cobro",
        summary:
          "Tu equipo trabaja sobre la misma ficha de contacto sin cambiar de herramienta: historial de chats, etapas, oportunidades, presupuestos, citas y cuotas pendientes.",
        bullets: [
          "Contactos con etapas configurables, segmentos guardados, empresas (razón social y CUIT) y catálogo de productos sincronizable con Meta.",
          "Agenda de citas en calendario con sincronización a Google Calendar por usuario, más tareas con fecha límite y avisos.",
          "Oportunidades por etapa, armado de presupuestos imprimibles o enviados en PDF por chat y seguimiento de cobranzas con cuenta corriente.",
          "Conversions API de Meta para avisar qué conversaciones nacidas de anuncios terminaron en interesado o venta.",
        ],
      },
      redes: {
        name: "Publicación y estadísticas en redes",
        short: "Redes sociales",
        title: "Programá contenido y medí resultados en todas tus cuentas",
        summary:
          "Conectá únicamente las cuentas propias de tu negocio en Facebook, Instagram, Threads, YouTube, TikTok, LinkedIn, X, Telegram, Discord y Slack.",
        bullets: [
          "Calendario unificado de publicaciones con biblioteca de medios compartida por la cuenta.",
          "Moderación y respuesta de comentarios, además de autorespuestas configurables en publicaciones de Instagram.",
          "Estadísticas de alcance e interacción y predicciones con machine learning (planes Pro y Max) sobre demanda y mejor horario.",
        ],
      },
      campanas: {
        name: "Campañas, encuestas y formularios de WhatsApp",
        short: "Campañas y encuestas",
        title: "Comunicá a escala y medí cada respuesta sin salir de WhatsApp",
        summary:
          "Enviá campañas masivas por etiquetas o bandeja usando plantillas aprobadas por Meta, respetando la calidad del número, el ritmo diario y las bajas automáticas cuando un contacto escribe BAJA.",
        bullets: [
          "Encuestas con botones o listas interactivas (de 2 a 10 opciones) desde el chat o en campañas.",
          "Formularios nativos de WhatsApp (Flows) de una o varias páginas con 8 tipos de pregunta y vista previa.",
          "Pestaña de Estadísticas con embudo por contacto, tiempos de respuesta, cruce de dos preguntas, exportación a CSV/Excel y análisis con el agente.",
        ],
      },
      conector: {
        name: "Reportes, gastos y «Traé tu agente»",
        short: "Conector y reportes",
        title:
          "Conectá tu propio asistente por MCP y llevate tus datos cuando quieras",
        summary:
          "Usá AloStudio desde el panel o conectá Claude, ChatGPT, Gemini (con Antigravity), Grok, Codex o Copilot con tu usuario y permisos mediante MCP y OAuth 2.0, además de tokens para automatizaciones.",
        bullets: [
          "Reportes de atención, tiempos, motivos de cierre y etapas descargables en CSV y Excel (XLSX).",
          "Pantalla de Gastos de WhatsApp e IA con topes mensuales configurables y alertas al 80 % y 100 %.",
          "Exportación completa de tu cuenta en un ZIP con planillas y archivos adjuntos, disponible incluso si pausás tu plan.",
        ],
      },
    },
  },
  relay: {
    managers: "Desde dónde se maneja AloStudio",
    web: "Web",
    caption:
      "Manejalo desde la web o traé tu agente, que trabaja con tu usuario y tus permisos.",
  },
  carousel: {
    label: "Redes con las que trabaja AloStudio",
    role: "carrusel",
    cardRole: "tarjeta",
    position: "{title}, {n} de {count}",
    email: "Correo",
    uses: {
      whatsapp: "Chats, llamadas, plantillas y campañas",
      instagram: "Mensajes, comentarios y publicaciones",
      messenger: "Mensajes de tu página en la bandeja",
      facebook: "Publicaciones y estadísticas de tu página",
      gmail: "Correos en la bandeja, con plantillas",
      telegram: "Chats con tu bot y posts en canales",
      threads: "Publicaciones programadas y estadísticas",
      tiktok: "Videos programados",
      x: "Posts programados",
      youtube: "Videos programados",
      linkedin: "Publicaciones programadas",
      discord: "Mensajes programados en tus canales",
      slack: "Mensajes programados en tus canales",
    },
  },
  voice: {
    eyebrow: "Agente de voz con IA",
    title: "Un asistente que atiende las llamadas de tu negocio",
    text: "Cuando un cliente te llama por WhatsApp, el agente de voz atiende, conversa con naturalidad y resuelve con la información real de tu negocio. Desde el saludo se presenta como IA.",
    items: [
      {
        title: "Atiende tus llamadas de WhatsApp",
        text: "Siempre, solo fuera de horario o cuando nadie del equipo atiende en 20 segundos. Lo elegís en cada bandeja.",
      },
      {
        title: "Conoce tu negocio",
        text: "Responde con lo que cargaste en «Sobre el negocio», el Centro de ayuda, tus productos y los documentos de tu base de conocimiento.",
      },
      {
        title: "Hace cosas mientras habla",
        text: "Agenda citas en horarios libres de verdad, guarda nombre y correo, crea oportunidades y mueve etapas en el CRM. Cada acción queda anotada en la conversación.",
      },
      {
        title: "Pasa la llamada a tu equipo",
        text: "Si el cliente pide hablar con una persona, le avisa y deja la conversación marcada con una nota para que alguien lo contacte.",
      },
    ],
    live: "Llamada de WhatsApp · la IA está atendiendo",
    tryIt: "Probá nuestro asistente",
    tryItHint: "Preguntale lo que quieras sobre AloStudio. Contesta por escrito y, con tu correo verificado, también por voz.",
  },
  how: {
    title: "Poné a andar tu operación en cuatro pasos",
    steps: [
      {
        title: "Creá tu cuenta",
        text: "Registrate en un minuto, confirmá tu correo y sumá hasta 5 personas de tu equipo sin costo adicional en cualquier plan.",
      },
      {
        title: "Conectá tus canales",
        text: "Vinculá WhatsApp Cloud API (con número nuevo o escaneando el QR de coexistencia), Instagram, Facebook, correo y tus redes.",
      },
      {
        title: "Cargá tu información",
        text: "Subí tus documentos, precios, audios o manuales a la Base de conocimiento y definí si la IA sugiere respuestas o atiende en vivo.",
      },
      {
        title: "Atendé, vendé y medí",
        text: "Seguí oportunidades, citas, cobros, campañas y reportes desde el panel o conectando tu asistente externo por MCP.",
      },
    ],
  },
  pricing: {
    title: "Precios claros, con 5 usuarios incluidos",
    text: "Arrancá con 30 días de prueba en Basic o Pro, o elegí Max si necesitás llamadas de WhatsApp e IA de voz.",
    compare: "Comparar planes en detalle",
    fallbackTitle: "Consultá todos los planes y límites por nivel",
    fallbackText:
      "Revisá qué incluye Basic, Pro y Max, los usuarios extra y los créditos de IA prepagos.",
    fallbackLink: "Ir a Precios",
  },
  data: {
    label: "YouTube, Google y tus datos",
    youtube:
      "Con permiso del dueño del canal, AloStudio sube los videos que el negocio programa en su calendario, lee y responde los comentarios de esos videos y muestra las estadísticas del canal. Nunca actúa sin una acción explícita del negocio.",
    youtubeAssistants:
      "Los asistentes externos (Claude, ChatGPT y otros) no publican en YouTube ni reciben datos del canal: lo que preparan queda como borrador y una persona aprueba cada video en AloStudio.",
    calendar:
      "Con Google Calendar, cada usuario puede sincronizar sus citas de la Agenda y sus tareas con fecha desde Ajustes → Mi perfil.",
    title: "Tus datos y control de acceso",
    use: "AloStudio usa los datos de las cuentas conectadas (Meta, Google, YouTube y otros canales) solo para prestar el servicio al negocio que las conectó: no los vende, no los usa para publicidad y no entrena modelos con ellos.",
    control:
      "Podés revocar integraciones, pedir borrado o exportar tu cuenta completa en ZIP en cualquier momento. Revisá el detalle en la {privacy}, los {terms} y la guía de {deletion}.",
    privacy: "política de privacidad",
    terms: "términos del servicio",
    deletion: "eliminación de datos",
    items: [
      {
        title: "Encuestas y Flows de WhatsApp",
        text: "Embudo, tiempos de respuesta y cruce de preguntas exportables.",
      },
      {
        title: "Reportes y control de gastos",
        text: "Métricas por bandeja y topes mensuales de IA y WhatsApp.",
      },
      {
        title: "Tus datos son tuyos",
        text: "Exportación en ZIP con planillas y archivos adjuntos.",
      },
    ],
  },
  about: {
    title: "Sobre nosotros",
    text: "Las personas detrás de AloStudio. Agarrá una tarjeta, tirala o tocala para darla vuelta.",
    card: "Tarjeta del equipo {n}",
  },
  faq: {
    title: "Dudas comunes antes de empezar",
    items: [
      {
        q: "¿Puedo conectar mi WhatsApp Business actual sin perder la app del celular?",
        a: "Sí. AloStudio soporta WhatsApp Cloud API con coexistencia por QR: conectás tu número desde el alta guiada de Meta, se importan tus contactos y hasta 6 meses de historial, y podés responder tanto desde AloStudio como desde el celular (con las reglas de Meta: sin grupos ni mensajes temporales, y abriendo la app móvil al menos cada 14 días).",
      },
      {
        q: "¿Cómo funcionan los 30 días de prueba y qué pasa si cancelo?",
        a: "Los planes Basic y Pro incluyen 30 días de prueba gratis (una prueba por cuenta); Max comienza sin prueba. Si cancelás o falla un cobro de renovación (con 7 días de gracia), tus conversaciones, contactos y archivos no se borran y siempre podés descargar un ZIP completo desde Ajustes → Exportar datos.",
      },
      {
        q: "¿Cuántos usuarios incluye cada plan?",
        a: "Basic, Pro y Max incluyen 5 usuarios cada uno (administradores y operadores, contando invitaciones pendientes). Los bots, la IA y los tokens de API o MCP no ocupan lugares. Si tu equipo supera los 5 usuarios, podés sumar usuarios extra por mes.",
      },
      {
        q: "¿Cómo se cobran la IA y los mensajes de WhatsApp?",
        a: "Cada plan trae créditos de IA todos los meses (4.000 en Basic, 12.000 en Pro y 30.000 en Max; 2.000 durante la prueba gratis). Si necesitás más, cargás créditos de IA desde USD 5 que no vencen. Los mensajes de WhatsApp se los pagás directo a Meta, con tu propio medio de pago: AloStudio nunca los paga ni te los cobra, y te muestra el gasto estimado en la pantalla de Gastos. Meta cobra las plantillas que entrega; las respuestas comunes son gratis hasta 1.000 por mes en cada número, y después también las cobra.",
      },
      {
        q: "¿Puedo conectar Claude, ChatGPT u otro asistente a mi cuenta?",
        a: "Sí. Con el conector «Traé tu agente» (servidor MCP y OAuth 2.0) aprobás el acceso con tu usuario desde Ajustes → Apps OAuth, o generás tokens de servidor en Ajustes → API y MCP para integrarlo con herramientas como n8n.",
      },
      {
        q: "¿Qué hace AloStudio con los datos de mis cuentas y mis clientes?",
        a: "Los datos se usan únicamente para operar el panel de la cuenta que los conectó. AloStudio no vende datos, no los utiliza para publicidad y no entrena modelos de inteligencia artificial con tu información ni con la de tus clientes.",
      },
    ],
  },
  closing: {
    title: "Ordená tu atención y tus redes en un solo panel",
    text: "Creá tu cuenta, invitá a tu equipo y conectá tus canales en minutos.",
    plans: "Ver planes y precios",
  },
  plans: {
    metaChannels:
      "Meta (WhatsApp, Instagram, Facebook y Threads) + correo, chat web y API",
    allChannels:
      "Todos los canales y redes (Meta, correo, chat web, API, Telegram, SMS, YouTube, TikTok, LinkedIn, X, Discord y Slack)",
    users: "{count} usuarios incluidos (administradores y operadores)",
    aiCap: "{count} créditos de IA por mes + recarga sin vencimiento",
    knowledge:
      "Base de conocimiento: {documents} documentos · {storage} · {minutes} min/mes de audio y video",
    forecasts:
      "Predicciones con ML (demanda, gasto y rendimiento de publicaciones)",
    calls:
      "Llamadas de WhatsApp desde el navegador, grabación, resumen e IA de voz",
    writingAssist: "Ayuda de IA al escribir (corregir, traducir y resumir)",
    callsAndForecasts: "Llamadas de WhatsApp e IA de voz + predicciones con ML",
    hasForecasts: "Incluye predicciones con ML",
    extraUser: "{amount}/mes por usuario extra",
    popular: "Más elegido",
    perMonth: "/ mes",
    trial: "{days} días de prueba gratis con {count} créditos de IA",
    noTrial: "Sin prueba gratis",
    choose: "Elegir {plan}",
  },
  pricingPage: {
    meta: {
      title: "Precios y planes · AloStudio",
      description:
        "Planes Basic, Pro y Max de AloStudio con 5 usuarios incluidos, tope mensual de IA, créditos prepagos sin vencimiento y límites claros de Base de conocimiento.",
      ogDescription:
        "Elegí entre Basic (USD 30/mes), Pro (USD 60/mes) y Max (USD 120/mes), todos con 5 usuarios incluidos.",
    },
    title: "Elegí el plan que acompaña a tu equipo",
    text: "Empezá con 30 días de prueba gratis en Basic o Pro, o pasá directo a Max si necesitás llamadas de WhatsApp e IA de voz. Cambiás de plan o cancelás cuando quieras desde el portal de pagos.",
    note: "Planes mensuales en USD · 5 usuarios incluidos en todos",
    unavailableTitle:
      "No pudimos cargar el detalle de los planes en este momento",
    unavailableText:
      "Intentá recargar en unos segundos o escribinos a {email}.",
    backHome: "Volver al inicio",
    extra: {
      title: "Usuarios adicionales por unidad",
      priceLabel: "Precio por usuario extra",
      unit: "/ usuario / mes",
      contact:
        "¿Necesitás una instalación dedicada o más usuarios desde el día uno? Escribinos a {email}.",
    },
    credits: {
      title: "Créditos de IA prepagos",
      text: "Si un mes superás el tope de IA incluido en tu plan, podés cargar saldo libre desde {amount} directo desde Ajustes → Facturación. El saldo no vence y se usa recién cuando se terminan los créditos del plan.",
      textExpires:
        "Si un mes superás el tope de IA incluido en tu plan, podés cargar saldo libre desde {amount} directo desde Ajustes → Facturación. El saldo tiene vencimiento y se usa recién cuando se terminan los créditos del plan.",
      load: "Carga (USD, sin impuestos)",
      credited: "Recibís",
      count: "{count} créditos",
      note: "Como referencia, una respuesta de la IA en el chat suele gastar menos de 1 crédito y un minuto de llamada con la IA, unos 100.",
    },
    table: {
      title: "Qué incluye cada plan, sin letra chica",
      text: "Todos los límites corresponden a la configuración real de cada plan en AloStudio.",
      concept: "Concepto",
      price: "Precio mensual",
      trial: "Prueba gratis",
      trialDays: "{days} días, con {count} créditos de IA",
      noTrial: "Sin prueba",
      users: "Usuarios incluidos",
      usersCount: "{count} usuarios",
      extraUser: "Usuario extra (por unidad)",
      inbox: "Canales en Bandeja unificada",
      networks: "Publicación en redes",
      calls: "Llamadas de WhatsApp e IA de voz",
      forecasts: "Predicciones con ML (demanda, gasto y redes)",
      aiCap: "Tope mensual de IA incluido",
      documents: "Base de conocimiento · Documentos",
      documentsCount: "Hasta {count}",
      storage: "Base de conocimiento · Almacenamiento",
      media: "Base de conocimiento · Audio y video / mes",
      mediaCount: "{count} min / mes",
      rest: "CRM, campañas, encuestas, formularios, MCP y exportación ZIP",
      included: "Incluido",
      notIncluded: "No incluido",
    },
    commonTitle: "Incluido en Basic, Pro y Max",
    faqTitle: "Preguntas sobre pagos y planes",
    faqs: [
      {
        q: "¿Cómo se cobran los impuestos y las facturas?",
        a: "Los cobros se procesan a través de Polar como Merchant of Record. Los precios publicados son en USD sin impuestos; al momento del pago Polar aplica los impuestos correspondientes a tu país y emite los comprobantes desde el portal de facturación.",
      },
      {
        q: "¿Cuántas pruebas gratis puedo usar?",
        a: "Los planes Basic y Pro ofrecen 30 días de prueba gratis (una prueba por cuenta; Max no incluye prueba). Podés cancelar en cualquier momento desde Ajustes → Facturación antes de que termine el período.",
      },
      {
        q: "¿Qué pasa si falla un pago de renovación?",
        a: "Si una renovación falla, la cuenta mantiene el acceso durante 7 días de gracia mientras Polar reintenta el cobro y te avisamos para actualizar la tarjeta. Pasado ese plazo la cuenta queda en pausa sin borrar ningún dato hasta regularizar.",
      },
      {
        q: "¿El costo de los mensajes de WhatsApp está incluido?",
        a: "No. Los mensajes de WhatsApp se los pagás directo a Meta, con tu propio medio de pago: AloStudio nunca los paga ni te los cobra. Meta cobra las plantillas que entrega; las respuestas comunes son gratis hasta 1.000 por mes en cada número, y después también las cobra. El precio depende del tipo de mensaje y del país de quien lo recibe: mirá los {rates}. El tope del plan y los créditos prepagos se destinan únicamente al consumo de inteligencia artificial dentro de AloStudio.",
      },
    ],
    whatsappRates: "precios de Meta",
    ctaTitle: "¿Listo para probar AloStudio con tu equipo?",
    ctaText: "Creá tu cuenta y elegí el plan al ingresar al panel.",
  },
  /**
   * The texts the plans endpoint sends, as written in
   * `app/domains/billing/catalog.py`: `catalogText` finds one here by its
   * Spanish and answers with the same position of the visitor's language.
   */
  catalog: [
    "Correo",
    "Chat web",
    "Para ordenar tus canales de Meta, correo y chat web",
    "Todas las redes, más IA, predicciones y mayor capacidad",
    "Operación completa con llamadas de WhatsApp e IA de voz",
    "Cada plan incluye 5 usuarios (administradores y operadores; los bots, la IA y los tokens MCP no consumen lugares). Si tu equipo crece, podés sumar usuarios adicionales por mes.",
    "5 usuarios incluidos (administradores y operadores)",
    "Bandeja unificada con equipos, etiquetas, respuestas rápidas y notas privadas",
    "WhatsApp Cloud API con coexistencia por QR, plantillas, campañas, encuestas y formularios",
    "CRM completo: contactos, empresas, agenda con Google Calendar, tareas, oportunidades, presupuestos y cobranzas",
    "IA para atención en chat y agente de IA en el panel",
    "Base de conocimiento (PDF, Office, imágenes con OCR, audio y video) con permisos por cliente y equipo",
    "Conector «Traé tu agente» por MCP y OAuth (Claude, ChatGPT, Codex, Copilot) y exportación de datos en ZIP",
    "Reportes descargables en CSV/Excel y control de gastos con topes mensuales",
  ],
} as const;

type Widen<T> = T extends string
  ? string
  : { readonly [K in keyof T]: Widen<T[K]> };

export type LandingText = Widen<typeof es>;
