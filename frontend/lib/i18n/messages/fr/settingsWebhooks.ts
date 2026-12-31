import type { settingsWebhooks as es } from "../es/settingsWebhooks";
import type { Strings } from "../types";

export const settingsWebhooks: Strings<typeof es> = {
  urlRequired: "L’URL est obligatoire.",
  eventsRequired: "Choisissez au moins un événement auquel vous abonner.",
  saveFailed: "Impossible d’enregistrer le webhook.",
  url: "URL",
  inboxOptional: "Boîte de réception (facultatif)",
  inboxHint: "Si vous en choisissez une, les messages, les conversations et les campagnes des autres n’arrivent pas. Les contacts, les rendez-vous et les publications arrivent toujours : ils sont de tout le compte.",
  events: "Événements abonnés",
  create: "Créer le webhook",
  new: "Nouveau webhook",
  edit: "Modifier le webhook",
  loadFailed: "Impossible de charger les webhooks.",
  empty: "Aucun webhook pour l’instant.",
  deleteConfirm: "Supprimer ce webhook ?",
  eventsOne: "{count} événement",
  eventsMany: "{count} événements",
};
