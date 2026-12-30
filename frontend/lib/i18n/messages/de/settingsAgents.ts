import type { settingsAgents as es } from "../es/settingsAgents";
import type { Strings } from "../types";

export const settingsAgents: Strings<typeof es> = {
  nameEmailRequired: "Name und E-Mail sind Pflichtfelder.",
  inviteFailed: "Die Einladung konnte nicht gesendet werden.",
  invite: "Operator einladen",
  role: "Rolle",
  roles: {
    agent: "Operator",
    administrator: "Administrator",
  },
  inviteNote: "Die Person bekommt eine E-Mail mit einem Link, um ihr Passwort festzulegen.",
  sendInvite: "Einladung senden",
  extraUserTitle: "Dein Tarif enthält {included} Benutzer",
  extraUserConfirm:
    "Mit dieser Einladung sind es {people}: {extra} zusätzlich, {total} pro Monat. Das kommt auf deine nächste Rechnung, gegebenenfalls mit dem Anteil für diesen Monat.",
  extraUserAccept: "Akzeptieren und einladen",
  loadFailed: "Die Operatoren konnten nicht geladen werden.",
  empty: "In diesem Konto gibt es noch keine Operatoren.",
  roleFailed: "Die Rolle konnte nicht geändert werden.",
  removeFromAccount: "Aus dem Konto entfernen",
  removeConfirm:
    "{name} aus dem Konto entfernen? Die zugewiesenen Unterhaltungen sind dann niemandem zugewiesen, und die von dieser Person erstellten API-Schlüssel funktionieren nicht mehr.",
  removeNamed: "{name} entfernen",
  invited: "Wir haben eine Einladung an {email} gesendet. Der Link verfällt, sobald das Passwort festgelegt ist.",
};
