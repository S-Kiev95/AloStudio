import type { settingsHours as es } from "../es/settingsHours";
import type { Strings } from "../types";

export const settingsHours: Strings<typeof es> = {
  saveFailed: "Impossible d’enregistrer les horaires.",
  loading: "Chargement des horaires…",
  loadFailed: "Impossible de charger les horaires.",
  weekly: "Horaires hebdomadaires",
  useHours: "Utiliser ces horaires dans la boîte de réception",
  useHoursHint: "L’IA ne propose des rendez-vous que dans ces horaires, l’IA vocale s’en sert pour « hors horaires » et pour transférer les appels en direct, et le chat de votre site prévient quand il n’y a personne.",
  timezone: "Fuseau horaire",
  closed: "Fermé",
  allDay: "24 heures",
  opens: "Ouvre",
  closes: "Ferme",
  inboxesLoadFailed: "Impossible de charger les boîtes de réception.",
  noInboxes: "Aucune boîte de réception connectée pour l’instant.",
};
