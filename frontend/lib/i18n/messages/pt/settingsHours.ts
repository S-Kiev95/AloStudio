import type { settingsHours as es } from "../es/settingsHours";
import type { Strings } from "../types";

export const settingsHours: Strings<typeof es> = {
  saveFailed: "Não foi possível salvar o horário.",
  loading: "Carregando horário…",
  loadFailed: "Não foi possível carregar o horário.",
  weekly: "Horário semanal",
  useHours: "Usar este horário na caixa de entrada",
  useHoursHint: "A IA só oferece horários dentro deste horário, e a IA de voz o usa para «fora do horário» e para passar chamadas ao vivo.",
  timezone: "Fuso horário",
  closed: "Fechado",
  allDay: "24 horas",
  opens: "Abre",
  closes: "Fecha",
  inboxesLoadFailed: "Não foi possível carregar as caixas de entrada.",
  noInboxes: "Ainda não há caixas de entrada conectadas.",
};
