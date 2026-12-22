/**
 * The chat on a customer's website (F22): what its visitors read on the
 * button and in the window. Spanish source.
 *
 * Kept out of `messages/`, like the landing's, because the window loads
 * nothing of the panel. Neutral Spanish, without «vos» or «tú»: they are the
 * customers' visitors and can be from anywhere.
 */
import type { Strings } from "../messages/types";

export const es = {
  open: "Abrir el chat",
  openUnread: "Abrir el chat ({count} sin leer)",
  close: "Cerrar el chat",

  greeting: "¡Hola! ¿En qué podemos ayudarte?",
  away: "Ahora no hay nadie disponible. Los mensajes quedan guardados y los respondemos al volver.",
  aiNotice: "Responde un asistente con IA",
  aiName: "{name} · Asistente con IA",
  /** Before their own messages, for screen readers. */
  me: "Yo",
  thread: "Conversación",
  older: "Ver mensajes anteriores",
  typing: "{name} está escribiendo…",
  answering: "Escribiendo…",

  write: "Escribir un mensaje",
  send: "Enviar",
  attach: "Adjuntar archivos",
  removeFile: "Quitar {name}",
  sending: "Enviando…",
  failed: "No se pudo enviar.",
  retry: "Reintentar",
  discard: "Descartar",
  tooMany: "Son muchos mensajes seguidos. Hay que esperar un momento.",
  notAllowed: "No es posible escribir en este chat.",
  tooManyFiles: "Se pueden enviar hasta 5 archivos por mensaje.",
  fileTooLarge: "{name}: el archivo supera los 10 MB.",
  fileType: "{name}: ese tipo de archivo no se puede enviar.",

  formTitle: "Antes de empezar",
  name: "Nombre",
  email: "Correo electrónico",
  emailHint: "nombre@ejemplo.com",
  phone: "Teléfono",
  phoneHint: "Con el código de país: +598 99 123 456",
  optional: "opcional",
  start: "Empezar",

  end: "Terminar el chat",
  endConfirm: "¿Terminar el chat?",
  endYes: "Terminar",
  endNo: "Seguir",
  ended: "El chat terminó. Al escribir de nuevo, se retoma.",

  verify: "Verificar el correo",
  verifyHint: "Enviamos un código a esa dirección. Así, la conversación se puede seguir desde cualquier dispositivo.",
  verifyFor: "Para seguir la conversación desde cualquier dispositivo.",
  google: "Continuar con Google",
  googleFor: "Un toque y listo: la conversación sigue en cualquier dispositivo.",
  orCode: "o con un código",
  googleFailed: "No se pudo verificar con Google. Se puede intentar de nuevo o usar un código.",
  googleBlocked: "El navegador no dejó abrir la ventana de Google. Se puede permitir para esta página o usar un código.",
  codeSend: "Enviar el código",
  codeSent: "Enviamos un código a {name}. Vence en 10 minutos. Si no aparece, puede estar en correo no deseado.",
  code: "Código de 6 números",
  codeConfirm: "Verificar",
  codeWrong: "El código no es correcto o ya venció.",
  codeTooMany: "Se pidieron muchos códigos. Hay que esperar una hora para pedir otro.",
  codeFailed: "No se pudo completar. Hay que intentar de nuevo en un momento.",
  codeAgain: "Corregir el correo o pedir otro código",
  back: "Volver",
  verified: "Correo verificado",
  leave: "Salir",
  leaveConfirm: "¿Salir? En este dispositivo ya no se verá la conversación hasta verificar el correo otra vez.",
  leaveNo: "Quedarse",

  talk: "Hablar con la IA",
  voiceFor: "Por voz, hasta {minutes} minutos por día.",
  voiceFirst: "Primero se verifica el correo.",
  voiceReady: "El navegador va a pedir permiso para usar el micrófono: hay que elegir «Permitir».",
  voiceStart: "Empezar a hablar",
  voiceConnecting: "Conectando…",
  voiceOn: "Hablando con la IA",
  listening: "Escuchando",
  thinking: "Pensando",
  speaking: "Respondiendo",
  voiceLeft: "Tiempo restante",
  mute: "Silenciar el micrófono",
  hangUp: "Terminar la llamada",
  voiceVerify: "Para hablar por voz primero hay que verificar el correo.",
  micBlocked: "El navegador tiene bloqueado el micrófono. Para permitirlo, hay que tocar el ícono que está junto a la dirección de la página, activar «Micrófono» y reintentar. Si el chat se abrió dentro de otra app, hay que abrirlo en el navegador.",
  micMissing: "No se encontró un micrófono en este dispositivo. Al conectar uno, se puede reintentar.",
  voiceNoMinutes: "Ya se usó el tiempo de voz de hoy. La conversación puede seguir por escrito.",
  voiceWithPerson: "Una persona del equipo sigue esta conversación por escrito.",
  voiceBusy: "No se pudo iniciar la llamada. La conversación puede seguir por escrito.",
  voiceCut: "La llamada se cortó. Se puede volver a llamar o seguir por escrito.",
  call: "Llamada de voz",
};

export type WebChatText = Strings<typeof es>;
