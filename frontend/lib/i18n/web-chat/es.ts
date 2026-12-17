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
};

export type WebChatText = Strings<typeof es>;
