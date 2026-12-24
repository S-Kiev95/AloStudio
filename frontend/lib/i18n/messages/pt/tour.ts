import type { tour as es } from "../es/tour";
import type { Strings } from "../types";

export const tour: Strings<typeof es> = {
  open: "Ver o tour",
  step: "{at} de {total}",
  welcome: {
    title: "Boas-vindas ao AloStudio",
    titleNamed: "{name}, boas-vindas ao AloStudio",
    text: "Em um minuto mostramos onde está o principal. Se preferir ver depois, fica no seu menu do usuário, no canto superior direito.",
    start: "Quero ver",
    later: "Agora não",
  },
  menu: "Este botão abre o menu, com todas as seções.",
  calendar: "Programe publicações para suas redes e veja quais já saíram.",
  agent: "Peça algo com suas palavras, como buscar uma conversa ou preparar uma publicação. Antes de mudar algo, ele mostra para você confirmar.",
  conversations: "Aqui chegam as mensagens do WhatsApp, Instagram, Messenger e dos outros canais que você conectar. Você responde tudo em um só lugar.",
  crm: "Seus contatos, as vendas em andamento, as tarefas e a agenda de compromissos.",
  settings: "Conecte seus canais, adicione sua equipe e prepare a IA que atende seus clientes.",
  settingsAgent: "Seu perfil, o idioma e quais avisos você recebe.",
  help: "Não encontrou algo? Pergunte aqui e receba ajuda para achar na tela.",
  ready: {
    title: "Pronto, você já conhece o principal",
    connect: "O primeiro passo é conectar um canal: aí as mensagens começam a chegar.",
    again: "Você pode repetir este tour quando quiser, no seu menu do usuário.",
    connectButton: "Conectar um canal",
    explore: "Explorar por conta própria",
  },
  back: "Voltar",
  next: "Próximo",
  close: "Sair do tour",
};
