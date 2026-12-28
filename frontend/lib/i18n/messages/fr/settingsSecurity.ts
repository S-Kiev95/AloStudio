import type { settingsSecurity as es } from "../es/settingsSecurity";
import type { Strings } from "../types";

export const settingsSecurity: Strings<typeof es> = {
  fillAll: "Remplissez les trois champs.",
  mismatch: "La confirmation ne correspond pas au nouveau mot de passe.",
  changeFailed: "Impossible de changer le mot de passe.",
  changePassword: "Changer le mot de passe",
  updated: "Votre mot de passe a été mis à jour. Sur vos autres appareils, il faudra vous reconnecter.",
  current: "Mot de passe actuel",
  new: "Nouveau mot de passe",
  min8Short: "8 caractères minimum.",
  repeat: "Répéter le nouveau mot de passe",
  update: "Mettre à jour le mot de passe",
};
