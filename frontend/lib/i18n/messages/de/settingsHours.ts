import type { settingsHours as es } from "../es/settingsHours";
import type { Strings } from "../types";

export const settingsHours: Strings<typeof es> = {
  saveFailed: "Die Öffnungszeiten konnten nicht gespeichert werden.",
  loading: "Öffnungszeiten werden geladen…",
  loadFailed: "Die Öffnungszeiten konnten nicht geladen werden.",
  weekly: "Wöchentliche Zeiten",
  useHours: "Diese Zeiten im Posteingang verwenden",
  useHoursHint: "Die KI bietet Termine nur innerhalb dieser Zeiten an, die Sprach-KI nutzt sie für „außerhalb der Zeiten“ und um Anrufe live weiterzugeben, und der Chat deiner Website sagt Bescheid, wenn niemand da ist.",
  timezone: "Zeitzone",
  closed: "Geschlossen",
  allDay: "24 Stunden",
  opens: "Öffnet",
  closes: "Schließt",
  inboxesLoadFailed: "Die Posteingänge konnten nicht geladen werden.",
  noInboxes: "Noch keine Posteingänge verbunden.",
};
