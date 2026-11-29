import type { oauth as es } from "../es/oauth";
import type { Strings } from "../types";

export const oauth: Strings<typeof es> = {
  scope: {
    readPosts: "Ver suas publicações, canais e estatísticas",
    readConversations: "Ver conversas e contatos",
    writePosts: "Agendar e excluir publicações",
    writeConversations: "Responder e organizar conversas",
    operateConversations: "Responder conversas das suas caixas, contatos, oportunidades e compromissos",
    adminWrite: "Publicar nas redes, criar campanhas, gerenciar produtos e etiquetas",
  },
  cannotAuthorize: "Não é possível autorizar",
  invalidRequest: "O pedido do app não é válido.",
  backToApp: "Voltar ao AloStudio",
  createdBy: "Criado por",
  selfRegistered: "Este app se registrou sozinho e escolheu o próprio nome. Continue só se você reconhece {host}.",
  willBeAbleTo: "Vai poder:",
  whichAccount: "Em qual conta?",
  roleNotAllowed: "Sua função nesta conta não permite dar esse acesso",
  sendFailed: "Não foi possível enviar sua resposta.",
  authorize: "Autorizar",
  wantsAccess: "{app} quer acessar sua conta do AloStudio",
  privacyTitle: "Seus dados vão para {app}",
  privacyNotice: "As mensagens e os contatos consultados por este assistente são processados no provedor de {app} com sua própria assinatura e políticas de privacidade. Em planos pessoais, desative o treinamento com suas conversas.",
  redirectNote: "Você será levado para {host}. Você pode remover o acesso quando quiser em Configurações → Apps OAuth.",
};
