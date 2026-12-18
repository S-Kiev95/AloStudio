import type { dataGraph as es } from "../es/dataGraph";
import type { Strings } from "../types";

export const dataGraph: Strings<typeof es> = {
  title: "Relações",
  intro: "Com o que está vinculado na conta: conversas, oportunidades, compromissos, produtos, campanhas, anúncios e agentes. Toque em um contato ou conversa para abri-lo.",
  depthLabel: "Alcance",
  depth1: "Diretas",
  depth2: "Dois passos",
  loadFailed: "Não foi possível carregar as relações.",
  empty: "Ainda não tem relações.",
  truncated: "Há mais relações do que cabem: mostrando as primeiras.",
  graphLabel: "Desenho das relações",
  kinds: {
    contact: "Contato",
    conversation: "Conversa",
    product: "Produto",
    campaign: "Campanha",
    ad: "Anúncio",
    agent: "Agente",
    opportunity: "Oportunidade",
    appointment: "Compromisso",
    company: "Empresa",
    label: "Etiqueta",
    post: "Publicação",
  },
};
