/**
 * The privacy policy's text, kept apart from its rendering.
 *
 * WHY THIS IS A FILE AND NOT A CMS ENTRY: Meta fetches the policy URL to
 * validate it before letting the app go live, and reads it again at App
 * Review. It has to answer an anonymous GET with real HTML, always —
 * which rules out anything that could be unpublished, expire, or sit
 * behind a login.
 *
 * Who operates the deployment (name, mailbox, jurisdiction) lives in
 * `./operator.ts`, shared with the terms and the data-deletion page.
 */

import type { LegalSection } from "./operator";

export { OPERATOR } from "./operator";

export const PRIVACY_LAST_UPDATED = "30 de diciembre de 2026";

export type PrivacySection = LegalSection;

export const PRIVACY_SECTIONS: PrivacySection[] = [
  {
    title: "Qué es AloStudio",
    paragraphs: [
      "AloStudio es una plataforma de atención al cliente. Permite a una organización recibir y responder, desde un único lugar, los mensajes que le llegan por WhatsApp, Instagram, Facebook Messenger, correo electrónico, SMS, Telegram y un chat web.",
      "AloStudio actúa como encargado del tratamiento por cuenta de la organización que lo utiliza: es esa organización la que decide qué datos recoge de sus clientes y con qué finalidad. Si escribiste a una empresa y llegaste hasta acá, la responsable de tus datos es esa empresa, no la plataforma.",
    ],
  },
  {
    title: "Qué datos se tratan",
    paragraphs: [
      "Los datos que se almacenan son los estrictamente necesarios para sostener una conversación y darle continuidad:",
    ],
    bullets: [
      "Contenido de los mensajes intercambiados, incluidos los archivos adjuntos (imágenes, audios, documentos).",
      "Datos de contacto que el propio canal entrega: nombre público o usuario, número de teléfono, dirección de correo, identificador de la red social y foto de perfil.",
      "Metadatos de la conversación: fecha y hora, canal de origen, estado, agente asignado, etiquetas y notas internas del equipo.",
      "Datos de los agentes que usan la plataforma: nombre, correo, contraseña cifrada y registro de su actividad sobre las conversaciones.",
      "Credenciales técnicas de las cuentas conectadas (tokens de acceso de Meta y de los demás proveedores), guardadas para poder enviar y recibir en nombre de la organización.",
    ],
  },
  {
    title: "Para qué se usan",
    paragraphs: [
      "Únicamente para prestar el servicio: entregar los mensajes al equipo correcto, permitir responderlos, mantener el historial de la conversación, generar informes de atención agregados y notificar a los agentes.",
    ],
    bullets: [
      "No se venden datos personales a terceros.",
      "No se usan los mensajes para publicidad ni para perfilado comercial.",
      "No se entrenan modelos de inteligencia artificial con el contenido de las conversaciones.",
    ],
  },
  {
    title: "Datos obtenidos a través de Meta",
    paragraphs: [
      "Cuando la organización conecta una cuenta de Instagram, una Página de Facebook o un número de WhatsApp Business, AloStudio recibe de Meta los mensajes y comentarios dirigidos a esa cuenta, junto con el identificador y el nombre público de quien los envía. También recibe un token de acceso que le permite responder en nombre de esa cuenta.",
      "Ese acceso se limita a lo que la organización autorizó expresamente durante la conexión, y se puede revocar en cualquier momento desde la configuración de la cuenta de Meta correspondiente. Al revocarlo, AloStudio deja de recibir y de poder enviar mensajes por ese canal.",
      "El uso de estos datos se ajusta a las Políticas de la Plataforma de Meta.",
    ],
  },
  {
    title: "Publicación de contenido y estadísticas",
    paragraphs: [
      "AloStudio incluye un módulo de publicación que permite a la organización programar y publicar contenido en sus propias Páginas de Facebook, cuentas profesionales de Instagram, perfiles de Threads, canales de YouTube y cuentas de TikTok, LinkedIn y X, responder comentarios y consultar estadísticas de esas publicaciones.",
      "Para eso guarda la lista de Páginas y cuentas que la organización eligió conectar, el contenido que programa (texto, imágenes y videos), los identificadores de las publicaciones creadas y las métricas agregadas que Meta devuelve sobre ellas. No se accede a publicaciones de cuentas que la organización no conectó.",
    ],
  },
  {
    title: "Datos obtenidos a través de Google y YouTube",
    paragraphs: [
      "Cuando la organización conecta un canal de YouTube, AloStudio usa los Servicios de la API de YouTube con los permisos que la persona aprueba en la pantalla de Google: subir videos al canal (youtube.upload), leer los datos del canal, sus listas y sus videos (youtube.readonly), leer y responder comentarios y editar los videos que la organización publicó (youtube.force-ssl), y consultar las estadísticas del canal y de sus videos (yt-analytics.readonly).",
      "Con esos permisos AloStudio guarda el nombre, el identificador y la imagen del canal; los videos, títulos, descripciones, miniaturas y opciones que la organización programa; los identificadores de los videos publicados; los comentarios de esos videos que se muestran para responder; y las métricas agregadas que devuelve YouTube (vistas, tiempo de visualización, suscriptores y público por edad, género y país, sin datos de personas individuales). También guarda los tokens de acceso de Google para actuar en nombre del canal.",
      "Los datos de YouTube no se entregan a asistentes de inteligencia artificial, ni a los externos (como Claude o ChatGPT) ni al Agente de AloStudio, ni a otros sistemas conectados por webhooks: quedan afuera el nombre y la imagen del canal, los enlaces, los comentarios y las estadísticas. Un asistente externo tampoco puede publicar en YouTube: puede preparar un video con su título, su descripción y su fecha, que queda como borrador hasta que un administrador de la organización lo revisa y lo programa en AloStudio. Si el video lo prepara el Agente de AloStudio, se sube sólo después de que el administrador lo confirma en pantalla.",
      "Si una persona del equipo conecta su Google Calendar, AloStudio crea, actualiza y quita en su calendario principal los turnos y tareas con fecha que esa persona tiene en AloStudio. No lee el resto de sus eventos.",
      "Estos datos se usan sólo para mostrarle a la organización su propio canal y calendario y para hacer lo que ella pide desde AloStudio. No se venden, no se usan para publicidad, no se comparten con terceros salvo lo descrito en esta política y no se usan para entrenar modelos de inteligencia artificial. El uso y la transferencia a cualquier otra aplicación de la información recibida de las API de Google se ajusta a la Política de Datos del Usuario de los Servicios de API de Google (https://developers.google.com/terms/api-services-user-data-policy), incluidos los requisitos de Uso Limitado.",
      "Al conectar YouTube aceptás las Condiciones del Servicio de YouTube (https://www.youtube.com/t/terms). Google trata esos datos según su Política de Privacidad (https://policies.google.com/privacy). Podés revocar el acceso de AloStudio en cualquier momento desde la configuración de seguridad de tu cuenta de Google (https://myaccount.google.com/permissions) o desconectando el canal en AloStudio, que borra sus tokens y lo que AloStudio guardó de ese canal.",
    ],
  },
  {
    title: "Asistentes de inteligencia artificial externos",
    paragraphs: [
      "La organización puede conectar a su cuenta asistentes de inteligencia artificial de otros proveedores, como Claude, ChatGPT, Gemini o GitHub Copilot, mediante OAuth o un token de acceso (protocolo MCP). Ningún asistente accede a los datos sin que una persona de la organización, con sesión iniciada, lo autorice en la pantalla de permiso o cree el token en los ajustes. Los usuarios con rol de operador sólo pueden hacerlo si un administrador de la cuenta lo habilitó.",
      "Según el permiso otorgado, el asistente puede consultar o modificar conversaciones, notas internas, contactos y empresas (nombre, teléfono, correo, historial comercial y estado de cuenta), turnos, métricas y publicaciones de la cuenta elegida. Los datos de YouTube quedan afuera, y lo que prepara para ese canal es sólo un borrador.",
      "Lo que el asistente consulta viaja al proveedor de ese asistente, bajo la cuenta y el acuerdo que la organización o la persona tiene con él, y se rige por sus propias políticas. AloStudio no recibe ni guarda las credenciales de esas suscripciones. Algunos planes personales de esos proveedores usan las conversaciones para entrenar sus modelos salvo que se desactive esa opción: el compromiso de no entrenar modelos de esta política alcanza a AloStudio, no a los asistentes que la organización decide conectar.",
      "AloStudio registra cada herramienta que usa un asistente externo (fecha, persona, aplicación, herramienta y resultado) y marca en la bandeja los mensajes enviados a través de él. En las cuentas nuevas, los mensajes que redacta un asistente quedan como borrador hasta que una persona los envía. El acceso se puede revocar en cualquier momento desde Ajustes → Apps OAuth o Ajustes → API y MCP, con efecto inmediato.",
    ],
  },
  {
    title: "Base de conocimiento",
    paragraphs: [
      "La organización puede subir documentos propios, como listas de precios, reglamentos, contratos o grabaciones, para que sus agentes de inteligencia artificial respondan con ellos. Se leen en el servidor de la instalación: el texto de imágenes y escaneos con reconocimiento de texto, y lo que se dice en audios y videos con un modelo de transcripción que corre en el mismo servidor. Para leerlos no se envían a servicios externos.",
      "Cada documento indica qué clientes y qué personas del equipo pueden usarlo. Un documento de un cliente sólo se usa al hablar con ese cliente. Los fragmentos que un agente consulta para responder viajan al servicio de inteligencia artificial que la organización activó, igual que el resto de la conversación.",
      "Se registra cada búsqueda que encuentra algo: qué agente o persona preguntó, para qué cliente, la pregunta y los documentos usados. Ese registro lo ven los administradores de la cuenta y se borra a los 12 meses. Al borrar un documento se borra su archivo, y al borrar un contacto se borran sus documentos y sus búsquedas.",
    ],
  },
  {
    title: "Con quién se comparten",
    paragraphs: [
      "Con los proveedores necesarios para que el servicio funcione, y sólo en la medida en que hacen falta:",
    ],
    bullets: [
      "Los propios proveedores de mensajería (Meta, Twilio, Bandwidth, Telegram y el proveedor de correo), que son quienes transportan los mensajes.",
      "El proveedor de infraestructura donde se aloja la instalación.",
      "Servicios de inteligencia artificial, únicamente si la organización activa esas funciones y sólo con el texto necesario para la función solicitada.",
      "Los asistentes de inteligencia artificial externos que la organización conecte, según se describe en la sección anterior.",
      "Autoridades competentes, cuando exista una obligación legal.",
    ],
  },
  {
    title: "Cuánto tiempo se conservan",
    paragraphs: [
      "Las conversaciones y sus adjuntos se conservan mientras la organización mantenga activa su cuenta, salvo que fije un plazo menor. Los datos de los agentes se conservan mientras dure su vínculo con la organización.",
      "Al eliminarse una cuenta, se eliminan sus conversaciones, contactos, adjuntos y credenciales conectadas.",
    ],
  },
  {
    title: "Tus derechos",
    paragraphs: [
      "Podés solicitar acceder a tus datos, rectificarlos, eliminarlos, oponerte a su tratamiento o pedir una copia en formato legible. La solicitud se atiende en los plazos que fije la normativa aplicable.",
      "Como AloStudio trata los datos por cuenta de la organización con la que te comunicaste, lo más rápido suele ser dirigirse a ella. Si preferís, escribí a la dirección del pie de esta página y la derivamos.",
      "Los administradores de la organización pueden descargar en cualquier momento una copia de los datos de su cuenta desde Ajustes → Exportar datos: un archivo ZIP con una planilla por tabla y, si la piden, los archivos. No incluye contraseñas ni credenciales de los canales conectados. La copia queda disponible 7 días y después se borra.",
      "Este tratamiento se rige por la Ley N.º 18.331 de Protección de Datos Personales de Uruguay. Si considerás que tu solicitud no fue atendida, podés recurrir a la Unidad Reguladora y de Control de Datos Personales (URCDP).",
      "Para pedir que se borren tus datos, seguí las instrucciones de la página Eliminación de datos, enlazada al pie.",
    ],
  },
  {
    title: "Seguridad",
    paragraphs: [
      "Las contraseñas se almacenan cifradas con bcrypt y nunca en texto plano. Las credenciales de los canales conectados no se muestran completas en ninguna pantalla. El tráfico viaja sobre HTTPS. Los webhooks entrantes pueden verificarse por firma criptográfica para rechazar eventos que no provengan del proveedor.",
      "Ningún sistema es infalible: ante un incidente que afecte datos personales, se notificará conforme a la normativa aplicable.",
    ],
  },
  {
    title: "Cambios en esta política",
    paragraphs: [
      "Si esta política cambia de forma sustancial, se actualizará la fecha del encabezado y se comunicará a las organizaciones que usan la plataforma.",
    ],
  },
];
