import type { dataGraph as es } from "../es/dataGraph";
import type { Strings } from "../types";

export const dataGraph: Strings<typeof es> = {
  title: "Relations",
  intro: "Ce à quoi il est lié dans le compte : conversations, opportunités, rendez-vous, produits, campagnes, publicités et agents. Touchez un contact ou une conversation pour l’ouvrir.",
  depthLabel: "Portée",
  depth1: "Directes",
  depth2: "Deux pas",
  loadFailed: "Impossible de charger les relations.",
  empty: "Pas encore de relations.",
  truncated: "Il y a plus de relations que de place : seules les premières sont affichées.",
  graphLabel: "Dessin des relations",
  kinds: {
    contact: "Contact",
    conversation: "Conversation",
    product: "Produit",
    campaign: "Campagne",
    ad: "Publicité",
    agent: "Agent",
    opportunity: "Opportunité",
    appointment: "Rendez-vous",
    company: "Entreprise",
    label: "Étiquette",
    post: "Publication",
  },
};
