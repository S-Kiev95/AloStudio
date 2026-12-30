import type { settingsAgents as es } from "../es/settingsAgents";
import type { Strings } from "../types";

export const settingsAgents: Strings<typeof es> = {
  nameEmailRequired: "Le nom et l’e-mail sont obligatoires.",
  inviteFailed: "Impossible d’envoyer l’invitation.",
  invite: "Inviter un opérateur",
  role: "Rôle",
  roles: {
    agent: "Opérateur",
    administrator: "Administrateur",
  },
  inviteNote: "La personne recevra un e-mail avec un lien pour définir son mot de passe.",
  sendInvite: "Envoyer l’invitation",
  extraUserTitle: "Votre forfait inclut {included} utilisateurs",
  extraUserConfirm:
    "Avec cette invitation, vous serez {people} : {extra} en plus, {total} par mois. Le montant est ajouté à votre prochaine facture, avec la part de ce mois-ci s’il y a lieu.",
  extraUserAccept: "Accepter et inviter",
  loadFailed: "Impossible de charger les opérateurs.",
  empty: "Aucun opérateur dans ce compte pour l’instant.",
  roleFailed: "Impossible de changer le rôle.",
  removeFromAccount: "Retirer du compte",
  removeConfirm:
    "Retirer {name} du compte ? Ses conversations ne sont plus attribuées et les clés API créées par cette personne cessent de fonctionner.",
  removeNamed: "Retirer {name}",
  invited: "Nous avons envoyé une invitation à {email}. Le lien expire une fois le mot de passe défini.",
};
