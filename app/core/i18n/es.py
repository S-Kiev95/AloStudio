"""Spanish (the source). Rioplatense, with "vos", like the dashboard."""

MESSAGES: dict[str, str] = {
    # Shared pieces of every mail
    "mail.greeting": "Hola {name},",
    "mail.signoff": "— AloStudio",
    # Email confirmation
    "confirm.subject": "Confirmá tu email en AloStudio",
    "confirm.body": (
        "Para confirmar tu email y empezar a usar AloStudio, hacé clic acá:\n\n"
        "    {link}\n\n"
        "Si no creaste una cuenta, podés ignorar este email."
    ),
    # Password reset
    "reset.subject": "Elegí tu contraseña de AloStudio",
    "reset.body": (
        "Recibimos un pedido para elegir una contraseña nueva para tu cuenta de AloStudio.\n"
        "Hacé clic acá para elegirla:\n\n"
        "    {link}\n\n"
        "El enlace vence en 6 horas. Si no lo pediste, podés ignorar este email:\n"
        "tu contraseña no cambia."
    ),
    # Agent invitation
    "invite.subject": "Te invitaron a {account} en AloStudio",
    "invite.body": (
        '{inviter} te invitó a unirte a la cuenta "{account}" en AloStudio.\n\n'
        "Para terminar de configurar tu cuenta y elegir una contraseña, hacé clic acá:\n\n"
        "    {link}\n\n"
        "El enlace vence en 7 días. Si no esperabas esta invitación podés ignorar este email."
    ),
    # Notification mail
    "notif.subject.conversation_creation": "Nueva conversación #{n}",
    "notif.subject.conversation_assignment": "Se te asignó la conversación #{n}",
    "notif.subject.assigned_conversation_new_message": "Nuevo mensaje en la conversación #{n}",
    "notif.subject.conversation_bot_handoff": "La conversación #{n} pide atención de una persona",
    "notif.subject.crm_activity_due": "La tarea \"{title}\" venció",
    "notif.subject.usage_limit": "Tope de gasto: {title}",
    "notif.subject.default": "Nueva notificación",
    "notif.lead.conversation_creation": (
        "Se creó una nueva conversación en una bandeja de la que sos miembro."
    ),
    "notif.lead.conversation_assignment": "Se te asignó una conversación.",
    "notif.lead.assigned_conversation_new_message": (
        "Recibiste un nuevo mensaje en una conversación asignada a vos."
    ),
    "notif.lead.conversation_bot_handoff": (
        "El bot derivó una conversación al equipo: alguien tiene que responderla."
    ),
    "notif.lead.crm_activity_due": "Venció una tarea que tenés a cargo: {title}.",
    "notif.lead.usage_limit": "Se llegó a un tope de gasto mensual: {title}. Al 100 % se frenan las plantillas de WhatsApp o la IA hasta el mes que viene o hasta que subas el tope.",
    "notif.lead.default": "Tenés una nueva notificación en AloStudio.",
    "notif.body": (
        "{lead}\n\n"
        "Verla acá:\n\n"
        "    {link}\n\n"
        "Podés ajustar qué notificaciones recibís por email desde\n"
        "Ajustes → Notificaciones."
    ),
    # Web-push
    "push.title.conversation_creation": "Nueva conversación",
    "push.title.conversation_assignment": "Conversación asignada",
    "push.title.assigned_conversation_new_message": "Nuevo mensaje",
    "push.title.participating_conversation_new_message": "Nuevo mensaje",
    "push.title.conversation_mention": "Te mencionaron",
    "push.title.sla_missed_first_response": "SLA incumplido",
    "push.title.sla_missed_next_response": "SLA incumplido",
    "push.title.sla_missed_resolution": "SLA incumplido",
    "push.title.conversation_bot_handoff": "Piden atención de una persona",
    "push.title.crm_activity_due": "Tarea vencida",
    "notif.lead.usage_limit_plan": "Tope de IA de tu plan: {title}. Al 100 %, la IA sigue solo con créditos de IA (se descuentan solos); sin créditos se frena hasta el mes que viene o hasta que pases a un plan mayor.",
    "notif.lead.usage_limit_credit": "Créditos de IA: {title}. Quedan pocos o se terminaron: sin créditos, la IA se frena al pasar el tope del plan. Cargá más en Facturación.",
    "notif.lead.usage_limit_spike": "La IA gastó hoy mucho más que de costumbre: {title}. Revisá en Gastos qué la está usando.",
    "notif.subject.usage_limit_forecast": 'Gasto previsto sobre el tope: {title}',
    "notif.lead.usage_limit_forecast": 'Según la previsión, el gasto de este mes llega al tope antes de fin de mes: {title} (previsto / tope → día en que lo alcanzaría). Todavía no se frenó nada; revisá en Gastos qué lo está usando o subí el tope.',
    "push.title.usage_limit_forecast": 'Vas camino a pasar un tope',
    "notif.subject.conversation_volume_spike": 'Hoy entran más conversaciones de lo normal',
    "notif.subject.conversation_volume_drop": 'Hoy entran menos conversaciones de lo normal',
    "notif.lead.conversation_volume_spike": 'Hasta las {until} entraron {actual} conversaciones; para esta hora lo normal es entre {low} y {high}. Puede ser una campaña que prendió o un problema del que escriben muchos clientes: mirá la Bandeja.',
    "notif.lead.conversation_volume_drop": 'Hasta las {until} entraron {actual} conversaciones; para esta hora lo normal es entre {low} y {high}. Revisá que WhatsApp, Instagram y el resto de los canales sigan conectados.',
    "push.title.conversation_volume_spike": 'Más conversaciones de lo normal',
    "push.title.conversation_volume_drop": 'Menos conversaciones de lo normal',
    "push.title.usage_limit": "Tope de gasto",
    "push.title.default": "Notificación",
    "push.body": "Conversación #{n}",
    # WhatsApp notice: what goes in the template when the contact has no name
    "whatsapp.contact_fallback": "Un contacto",
    # A WhatsApp call in a conversation (F7)
    "calls.message": "Llamada de WhatsApp",
    # What Meta reads to both sides before recording a call (F7)
    "calls.default_purpose": "control de calidad y seguimiento de tu consulta",
    # Who said what, in a call's transcript
    "calls.speaker.business": "Operador",
    "calls.speaker.customer": "Cliente",
    # Asking a customer whether the business may call them (F7)
    "calls.permission.request": "¿Te podemos llamar por WhatsApp para ayudarte con tu consulta?",
    "calls.permission.template": "Te escribimos por tu consulta. ¿Te podemos llamar por WhatsApp para ayudarte?",
    "calls.permission.accepted": "Aceptó que lo llamen por WhatsApp (por 7 días)",
    "calls.permission.accepted_always": "Aceptó que lo llamen por WhatsApp (siempre)",
    "calls.permission.accepted_by_calling": "Al llamar, dejó que lo llamen de vuelta por 7 días",
    "calls.permission.rejected": "No quiere que lo llamen por WhatsApp",
    # A call nobody answered (F7): what the customer reads, and the label
    # that marks the conversation to call back
    "calls.missed.reply": "¡Hola! Vimos tu llamada y no pudimos atenderla. Te llamamos en unos minutos.",
    "calls.missed.label": "llamada-perdida",
    # The voice AI that answers calls (F7 paso 3): the label of a
    # conversation it handed to a person, what it says first and the
    # private note it leaves when it hands over
    "calls.ai.label": "pide-persona",
    "calls.ai.greeting": "Hola, gracias por llamar a {business}.",
    "calls.ai.disclaimer": "Soy un asistente de inteligencia artificial: lo que te diga es orientativo y no es vinculante.",
    "calls.speaker.ai": "IA de voz",
    "calls.ai.handoff_note": "La IA de voz derivó la llamada a una persona.\nMotivo: {reason}\nResumen: {summary}",
    "calls.ai.transfer_live": "Te paso ahora con una persona del equipo. Aguardá un momento en línea, por favor.",
    "calls.ai.transfer_later": "Una persona del equipo te va a contactar por este mismo WhatsApp lo antes posible.",
    # Why a conversation closed (F17): the default categories, and the
    # title of the private note a closing leaves
    "closing.default.answered": "Consulta respondida",
    "closing.default.enrolled": "Se inscribió",
    "closing.default.not_interested": "No le interesó",
    "closing.default.no_reply": "El cliente no respondió",
    "closing.default.spam": "Spam o número equivocado",
    "closing.note_title": "Nota de cierre",
    # Contact lifecycle (F17): the default stages, and the line a move
    # leaves in the conversation
    "lifecycle.default.new_lead.name": "Nuevo interesado",
    "lifecycle.default.new_lead.description": "Escribió por primera vez.",
    "lifecycle.default.hot_lead.name": "Muy interesado",
    "lifecycle.default.hot_lead.description": "Quiere avanzar.",
    "lifecycle.default.payment.name": "En pago",
    "lifecycle.default.payment.description": "Está pagando o por pagar.",
    "lifecycle.default.customer.name": "Cliente",
    "lifecycle.default.customer.description": "Ya compró.",
    "lifecycle.default.cold_lead.name": "Se enfrió",
    "lifecycle.default.cold_lead.description": "Dejó de responder o ya no le interesa.",
    "lifecycle.activity": "{name} cambió la etapa a {stage}",
    "lifecycle.activity_cleared": "{name} le sacó la etapa al contacto",
    "lifecycle.someone": "Alguien",
    # Agent chat (F17): actions it proposes and their arguments
    "agent.tool.read_done": "Consultó la cuenta",
    "agent.tool.write_done": "Hecho",
    "agent.tool.failed": "No se pudo completar",
    "agent.pending.title": "Confirmá esta acción",
    "agent.pending.confirm": "Confirmar",
    "agent.yes": "Sí",
    "agent.no": "No",
    "agent.args.conversation_id": "Conversación",
    "agent.args.contact_id": "Contacto",
    "agent.args.inbox_id": "Bandeja",
    "agent.args.team_id": "Equipo",
    "agent.args.assignee_id": "Asignada a",
    "agent.args.agent_id": "Operador",
    "agent.args.owner_id": "Responsable",
    "agent.args.content": "Mensaje",
    "agent.args.message": "Mensaje",
    "agent.args.private": "Nota privada",
    "agent.args.status": "Estado",
    "agent.args.priority": "Prioridad",
    "agent.args.labels": "Etiquetas",
    "agent.args.name": "Nombre",
    "agent.args.title": "Título",
    "agent.args.description": "Descripción",
    "agent.args.notes": "Notas",
    "agent.args.email": "Email",
    "agent.args.phone_number": "Teléfono",
    "agent.args.value": "Valor",
    "agent.args.currency": "Moneda",
    "agent.args.starts_at": "Desde",
    "agent.args.ends_at": "Hasta",
    "agent.args.due_at": "Vence",
    "agent.args.scheduled_at": "Fecha",
    "agent.args.product_id": "Producto",
    "agent.args.product_ids": "Productos",
    "agent.args.stage_id": "Etapa",
    "agent.args.active": "Activo",
    "agent.args.enabled": "Activado",
    "agent.status.pending": "Espera tu confirmación",
    "agent.status.invalid": "La propuesta no pasó la revisión",
    "agent.status.rejected": "Descartaste la propuesta",
    "agent.tool.list_publication_channels.done": "Consultó tus canales",
    "agent.tool.list_publication_channels.failed": "No pudo consultar tus canales",
    "agent.tool.list_media.done": "Revisó tu biblioteca de medios",
    "agent.tool.list_media.failed": "No pudo revisar la biblioteca de medios",
    "agent.tool.list_publications.done": "Revisó tu calendario",
    "agent.tool.list_publications.failed": "No pudo revisar el calendario",
    "agent.tool.get_publishing_analytics.done": "Consultó las estadísticas",
    "agent.tool.get_publishing_analytics.failed": "No pudo consultar las estadísticas",
    "agent.tool.create_publication.done": "Programó la publicación",
    "agent.tool.create_publication.failed": "No se pudo programar la publicación",
    "agent.tool.cancel_publication.done": "Borró la publicación",
    "agent.tool.cancel_publication.failed": "No se pudo borrar la publicación",
    "agent.pending.cancel_publication.title": "Borrar publicación",
    "agent.pending.cancel_publication.confirm": "Borrar",
    "agent.pending.create_publication.title": "Programar publicación",
    "agent.pending.create_publication.confirm": "Programar",
    "agent.pending.create_publication.confirm_now": "Publicar ahora",
    "agent.args.macro_id": "Macro",
    "agent.args.conversation_ids": "Conversaciones",
    "handoff.activity.contact": "Derivada al responsable de este chat",
    "handoff.activity.label": "Derivada por la etiqueta {label}",
    "handoff.activity.account": "Derivada al responsable general",
    "agent.free.busy": "El modo Free está ocupado con otra pregunta. Probá de nuevo en un momento.",
    "agent.free.down": "Servicios de AI temporalmente fuera, intenta mañana.",
    "campaigns.opt_out.reply": "Listo, no te vamos a mandar más campañas. Si querés volver a recibirlas, escribí ALTA.",
    "campaigns.opt_in.reply": "Listo, vas a volver a recibir nuestras novedades. Para dejar de recibirlas, escribí BAJA.",
    "campaigns.opt_out.activity": "El contacto pidió no recibir más campañas.",
    "campaigns.opt_in.activity": "El contacto volvió a aceptar campañas.",
    "campaigns.opt_out.meta": "Meta avisa que el contacto dejó de aceptar mensajes de promoción: no recibe más campañas.",
    "agent.media.off": "Esta instalación no tiene IA para leer capturas o audios.",
    "agent.media.type": "Ese archivo no sirve: mandá una imagen PNG, JPG o WebP, o un audio grabado acá.",
    "agent.media.size": "El archivo es muy grande (hasta 5 MB las imágenes).",
    "agent.media.seen": "En la captura: {text}",
    "agent.free.failed": "El modo Free no pudo responder. Probá de nuevo o usá Fast.",
    "agent.free.fast_hint": "En Free solo te explico cómo hacerlo. Si querés que lo haga yo, cambiá a Fast.",
    "ai_agent.activity.took": "Derivada a la IA de AloStudio",
    "ai_agent.note.summary": "IA, resumen para el equipo: {summary}",
    "ai_agent.note.failed": "La IA no pudo responder y pasó la conversación al equipo.",
    "ai_agent.note.loop": "La IA dejó de responder: contestó {count} veces en {minutes} minutos y del otro lado puede haber otro bot. Revisá la conversación antes de devolvérsela.",
    "ai_agent.activity.released": "Una persona respondió: la IA deja de contestar en esta conversación",
    "ai_agent.done": "La IA hizo: {action}",
    "ai_agent.action.book": "Cita «{title}» el {when}",
    "ai_agent.action.contact": "Datos del contacto: {fields}",
    "ai_agent.action.stage": "Etapa: {stage}",
    "ai_agent.action.label": "Etiqueta: {label}",
    "ai_agent.action.opportunity": "Oportunidad «{title}»",
    "ai_agent.appointment_title": "Cita",
    "ai_agent.appointment_note": "Agendada por la IA desde la conversación #{n}",
    "decisions.priority_set": "La IA ({model}) puso la prioridad {level}",
    "decisions.priority_set_because": "La IA ({model}) puso la prioridad {level}: {reason}",
    "decisions.level.low": "Baja",
    "decisions.level.medium": "Media",
    "decisions.level.high": "Alta",
    "decisions.level.urgent": "Urgente",
    # Data export (F19): its notice and the README inside the ZIP
    "notif.subject.data_export": "Tu exportación de datos está lista",
    "notif.subject.data_export_failed": "No se pudo preparar tu exportación de datos",
    "notif.lead.data_export": "La exportación de los datos de la cuenta que pediste está lista ({title}). La podés descargar durante 7 días desde Ajustes → Exportar datos.",
    "notif.lead.data_export_failed": "No se pudo preparar la exportación de los datos de la cuenta que pediste. Mirá el motivo en Ajustes → Exportar datos y pedila de nuevo.",
    "push.title.data_export": "Exportación lista",
    "push.title.data_export_failed": "La exportación falló",
    "export.readme.title": "Datos de la cuenta «{account}» en AloStudio",
    "export.readme.made": "Exportados el {date} a pedido de {user}.",
    "export.readme.made_anonymous": "Exportados el {date}.",
    "export.readme.with_files": "Incluye los archivos: adjuntos de las conversaciones, documentos de la Base de conocimiento y la biblioteca de medios, cada uno en la carpeta files/ de su área.",
    "export.readme.without_files": "No incluye los archivos (adjuntos, documentos y medios), solo las tablas. Para tenerlos, pedí otra exportación con los archivos.",
    "export.readme.format": "Cada .csv es una tabla: la primera fila tiene los nombres de las columnas y cada fila siguiente es un registro. Están en UTF-8, separados por comas. Para abrirlos en Excel: Datos → Desde texto/CSV.",
    "export.readme.ids": "Las columnas que terminan en _id relacionan las tablas: por ejemplo, contact_id en conversations/conversations.csv es el id de contacts/contacts.csv. Las fechas están en UTC, en formato ISO 8601.",
    "export.readme.formula": "Un texto que empieza con =, +, - o @ lleva un apóstrofo adelante, para que la planilla no lo ejecute como fórmula.",
    "export.readme.folders": "Carpetas:",
    "export.readme.folder.account": "la cuenta, el equipo, las bandejas y cómo está configurada la bandeja (etiquetas, respuestas rápidas, macros, automatizaciones)",
    "export.readme.folder.contacts": "los contactos, sus notas, empresas y etapas",
    "export.readme.folder.conversations": "las conversaciones, sus mensajes y adjuntos, encuestas, llamadas, comentarios de Instagram y campañas",
    "export.readme.folder.crm": "embudos, oportunidades, tareas, pagos, productos y turnos",
    "export.readme.folder.knowledge": "la Base de conocimiento: documentos, quién los ve, el texto leído y las consultas",
    "export.readme.folder.help_center": "el Centro de ayuda: portales, categorías y artículos",
    "export.readme.folder.publishing": "publicaciones, sus redes, firmas, la biblioteca de medios y las publicaciones de Instagram",
    "export.readme.not_included": "No incluye las contraseñas ni las credenciales de los canales conectados, ni la facturación y los gastos (están en Polar y en Gastos), ni lo que se vuelve a calcular (informes y vectores de búsqueda).",
    "export.readme.rows": "Filas por tabla:",
    "export.readme.missing": "Estos archivos no se pudieron copiar:",
    "notif.subject.scheduled_message_failed": "No salió un mensaje programado en la conversación #{n}",
    "notif.lead.scheduled_message_failed": "Un mensaje que programaste no se mandó. Entrá a la conversación para ver por qué y mandarlo de nuevo (si pasaron 24 h desde el último mensaje del cliente, por WhatsApp solo sale con una plantilla).",
    "push.title.scheduled_message_failed": "No salió un mensaje programado",
    "scheduled_messages.activity.window_closed": "No se mandó un mensaje programado: pasaron 24 h desde el último mensaje del cliente y WhatsApp solo acepta plantillas aprobadas",
    "scheduled_messages.activity.send_failed": "No se pudo mandar un mensaje programado",
}
