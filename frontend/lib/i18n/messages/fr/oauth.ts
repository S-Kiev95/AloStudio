import type { oauth as es } from "../es/oauth";
import type { Strings } from "../types";

export const oauth: Strings<typeof es> = {
  scope: {
    readPosts: "Voir vos publications, canaux et statistiques",
    readConversations: "Voir les conversations et les contacts",
    writePosts: "Programmer et supprimer des publications",
    writeConversations: "Répondre aux conversations et les organiser",
    operateConversations: "Répondre aux conversations de vos boîtes, contacts, opportunités et rendez-vous",
    adminWrite: "Publier sur les réseaux, créer des campagnes, gérer les produits et étiquettes",
  },
  cannotAuthorize: "Autorisation impossible",
  invalidRequest: "La demande de l’app n’est pas valide.",
  backToApp: "Retour à AloStudio",
  createdBy: "Créée par",
  selfRegistered: "Cette app s’est enregistrée seule et a choisi son nom. Continuez seulement si vous reconnaissez {host}.",
  willBeAbleTo: "Elle pourra :",
  whichAccount: "Sur quel compte ?",
  roleNotAllowed: "Votre rôle sur ce compte ne permet pas d’accorder cet accès",
  sendFailed: "Impossible d’envoyer votre réponse.",
  authorize: "Autoriser",
  wantsAccess: "{app} veut accéder à votre compte AloStudio",
  privacyTitle: "Vos données sont transmises à {app}",
  privacyNotice: "Les messages et contacts consultés par cet assistant sont traités chez le fournisseur de {app} selon votre abonnement et sa politique de confidentialité. Sur un forfait personnel, désactivez l’entraînement sur vos conversations.",
  redirectNote: "Vous serez redirigé vers {host}. Vous pouvez retirer l’accès à tout moment dans Paramètres → Apps OAuth.",
};
