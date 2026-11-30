import type { oauth as es } from "../es/oauth";
import type { Strings } from "../types";

export const oauth: Strings<typeof es> = {
  scope: {
    readPosts: "Deine Beiträge, Kanäle und Statistiken sehen",
    readConversations: "Konversationen und Kontakte sehen",
    writePosts: "Beiträge planen und löschen",
    writeConversations: "Konversationen beantworten und organisieren",
    operateConversations: "Konversationen deiner Posteingänge, Kontakte, Verkaufschancen und Termine bearbeiten",
    adminWrite: "In Netzwerken veröffentlichen, Kampagnen erstellen, Produkte und Labels verwalten",
  },
  cannotAuthorize: "Autorisierung nicht möglich",
  invalidRequest: "Die Anfrage der App ist ungültig.",
  backToApp: "Zurück zu AloStudio",
  createdBy: "Erstellt von",
  selfRegistered: "Diese App hat sich selbst registriert und ihren Namen selbst gewählt. Fahre nur fort, wenn du {host} kennst.",
  willBeAbleTo: "Sie kann:",
  whichAccount: "Für welches Konto?",
  roleNotAllowed: "Deine Rolle in diesem Konto erlaubt es nicht, diesen Zugriff zu gewähren",
  sendFailed: "Deine Antwort konnte nicht gesendet werden.",
  authorize: "Autorisieren",
  wantsAccess: "{app} möchte auf dein AloStudio-Konto zugreifen",
  privacyTitle: "Deine Daten gehen an {app}",
  privacyNotice: "Nachrichten und Kontakte, die dieser Assistent abruft, werden beim Anbieter von {app} unter deinem Abonnement und dessen Datenschutzrichtlinien verarbeitet. Deaktiviere bei privaten Tarifen das Modelltraining.",
  redirectNote: "Du wirst zu {host} weitergeleitet. Du kannst den Zugriff jederzeit unter Einstellungen → OAuth-Apps entziehen.",
};
