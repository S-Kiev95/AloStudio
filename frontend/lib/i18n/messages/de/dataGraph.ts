import type { dataGraph as es } from "../es/dataGraph";
import type { Strings } from "../types";

export const dataGraph: Strings<typeof es> = {
  title: "Beziehungen",
  intro: "Womit es im Konto verknüpft ist: Unterhaltungen, Verkaufschancen, Termine, Produkte, Kampagnen, Anzeigen und Agenten. Tippe auf einen Kontakt oder eine Unterhaltung, um sie zu öffnen.",
  depthLabel: "Reichweite",
  depth1: "Direkt",
  depth2: "Zwei Schritte",
  loadFailed: "Die Beziehungen konnten nicht geladen werden.",
  empty: "Noch keine Beziehungen.",
  truncated: "Es gibt mehr Beziehungen als Platz: die ersten werden angezeigt.",
  graphLabel: "Zeichnung der Beziehungen",
  kinds: {
    contact: "Kontakt",
    conversation: "Unterhaltung",
    product: "Produkt",
    campaign: "Kampagne",
    ad: "Anzeige",
    agent: "Agent",
    opportunity: "Verkaufschance",
    appointment: "Termin",
    company: "Firma",
    label: "Label",
    post: "Beitrag",
  },
};
