import type { gmailMcp as es } from "../es/gmailMcp";
import type { Strings } from "../types";

export const gmailMcp: Strings<typeof es> = {
  title: "Gmail para o Agente",
  intro: "O Agente busca e lê no Gmail da empresa, inclusive os e-mails antigos que nunca passaram pelo AloStudio. Toda a equipe o usa no chat do Agente, no modo Fast. Ele não traz e-mails para a Caixa de entrada: para isso existe o canal Gmail.",
  connectedAs: "Conectado a {email}",
  revoked: "O Google não aceita mais esta conexão. Se você não a refizer em 7 dias, ela é esquecida, com os chats que a usaram.",
  notInPlan: "Esta conta não tem mais este recurso: o Agente não usa a conexão. Você pode desconectá-la.",
  accessTitle: "O que ele pode fazer",
  access: {
    read: "Buscar e ler",
    write: "Buscar, ler e escrever",
  },
  accessHint: {
    read: "Não pode mudar nada no Gmail.",
    write: "Também rascunhos, etiquetas e envio de e-mails. Ele mostra cada mudança antes e só a faz se quem pediu confirmar.",
  },
  disclosure: "Ao conectar, toda a equipe, inclusive os operadores, pode ver qualquer e-mail dessa conta por meio do Agente. O AloStudio lê os e-mails sempre que alguém pede algo do Gmail ao Agente. O que ele lê é enviado à OpenAI, a IA do Agente, só para responder. A conexão e os chats ficam guardados com criptografia. Se você desconectar, a conexão e os chats que usaram o Gmail são apagados.",
  tickBox: "Na tela do Google, marque a caixa da permissão do Gmail: ela vem desmarcada.",
  connect: "Aceitar e conectar o Gmail",
  reconnect: "Aceitar e conectar de novo",
  disconnect: "Desconectar",
  disconnectTitle: "Desconectar o Gmail?",
  disconnectConfirm: "O Agente deixa de ver os e-mails, e os chats do Agente que os usaram são apagados, os de toda a equipe. No Gmail nada muda.",
  connecting: "Conectando o Gmail…",
  back: "Voltar ao AloStudio",
  problems: {
    unavailable: "Esta instalação não tem o Gmail para o Agente configurado.",
    state: "O link expirou ou era de outra pessoa. Tente de novo.",
    exchange: "O Google não aceitou a conexão. Tente de novo.",
    scope: "Na tela do Google, a permissão do e-mail ficou desmarcada. Tente de novo e marque-a.",
    no_refresh_token: "O Google não deu acesso permanente. Tente de novo.",
    other_account: "Você escolheu outro Gmail, não o que está conectado. Para trocar, desconecte primeiro o atual.",
    cancelled: "A conexão com o Google foi cancelada.",
    failed: "Não foi possível conectar com o Google.",
  },
};
