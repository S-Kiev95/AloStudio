import type { actions as es } from "../es/actions";
import type { Strings } from "../types";

export const actions: Strings<typeof es> = {
  apply: "Aplicar",
  cancel: "Cancelar",
  selectPlaceholder: "Selecionar…",
  edit: "Editar",
  clear: "Limpar",
  previous: "Anterior",
  next: "Próxima",
  addPlaceholder: "Adicionar…",
  back: "Voltar",
  send: "Enviar",
  close: "Fechar",
  retry: "Tentar de novo",
  discard: "Descartar",
  yes: "Sim",
  no: "Não",
  page: "Página {n}",
  delete: "Excluir",
  closeDialog: "Fechar diálogo",
  deleteFailed: "Não foi possível excluir.",
  save: "Salvar",
  confirm: "Confirmar",
  confirmTitle: "Confirmar ação",
  holdToConfirm: "Mantenha o botão pressionado para confirmar.",
};
