import type { settingsAgents as es } from "../es/settingsAgents";
import type { Strings } from "../types";

export const settingsAgents: Strings<typeof es> = {
  nameEmailRequired: "O nome e o email são obrigatórios.",
  inviteFailed: "Não foi possível enviar o convite.",
  invite: "Convidar operador",
  role: "Função",
  roles: {
    agent: "Operador",
    administrator: "Administrador",
  },
  inviteNote: "A pessoa vai receber um email com um link para definir a senha.",
  sendInvite: "Enviar convite",
  extraUserTitle: "Seu plano inclui {included} usuários",
  extraUserConfirm:
    "Com este convite serão {people}: {extra} a mais, {total} por mês. Entra na sua próxima fatura, com a parte deste mês que corresponder.",
  extraUserAccept: "Aceitar e convidar",
  loadFailed: "Não foi possível carregar os operadores.",
  empty: "Ainda não há operadores nesta conta.",
  roleFailed: "Não foi possível alterar a função.",
  removeFromAccount: "Remover da conta",
  removeConfirm:
    "Remover {name} da conta? As conversas ficam sem responsável e as chaves de API que essa pessoa criou deixam de funcionar.",
  removeNamed: "Remover {name}",
  invited: "Enviamos um convite para {email}. O link expira quando a senha for definida.",
};
