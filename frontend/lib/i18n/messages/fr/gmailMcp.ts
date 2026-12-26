import type { gmailMcp as es } from "../es/gmailMcp";
import type { Strings } from "../types";

export const gmailMcp: Strings<typeof es> = {
  title: "Gmail pour l’Agent",
  intro: "L’Agent cherche et lit dans le Gmail de l’entreprise, y compris les anciens e-mails jamais passés par AloStudio. Toute l’équipe l’utilise dans le chat de l’Agent, en mode Fast. Il n’apporte pas d’e-mails dans la Boîte de réception : le canal Gmail sert à cela.",
  connectedAs: "Connecté à {email}",
  revoked: "Google n’accepte plus cette connexion. Si vous ne la refaites pas sous 7 jours, elle est oubliée, avec les chats qui l’ont utilisée.",
  notInPlan: "Ce compte n’a plus cette fonction : l’Agent n’utilise pas la connexion. Vous pouvez la déconnecter.",
  accessTitle: "Ce qu’il peut faire",
  access: {
    read: "Chercher et lire",
    write: "Chercher, lire et écrire",
  },
  accessHint: {
    read: "Il ne peut rien changer dans Gmail.",
    write: "Aussi les brouillons, les libellés et l’envoi d’e-mails. Il montre chaque changement d’abord et ne le fait que si la personne qui l’a demandé le confirme.",
  },
  disclosure: "Une fois Gmail connecté, toute l’équipe, opérateurs compris, peut voir n’importe quel e-mail de ce compte par l’intermédiaire de l’Agent. AloStudio lit les e-mails chaque fois que quelqu’un demande à l’Agent quelque chose dans Gmail. Ce qu’il lit est envoyé à OpenAI, l’IA de l’Agent, uniquement pour répondre. La connexion et les chats sont enregistrés chiffrés. Si vous le déconnectez, la connexion et les chats qui ont utilisé Gmail sont supprimés.",
  tickBox: "Sur l’écran de Google, cochez la case de l’autorisation Gmail : elle n’est pas cochée d’avance.",
  connect: "Accepter et connecter Gmail",
  reconnect: "Accepter et reconnecter",
  disconnect: "Déconnecter",
  disconnectTitle: "Déconnecter Gmail ?",
  disconnectConfirm: "L’Agent ne voit plus les e-mails, et ses chats qui les ont utilisés sont supprimés, ceux de toute l’équipe. Rien ne change dans Gmail.",
  connecting: "Connexion de Gmail…",
  back: "Revenir à AloStudio",
  problems: {
    unavailable: "Gmail pour l’Agent n’est pas configuré sur cette installation.",
    state: "Le lien a expiré ou appartenait à quelqu’un d’autre. Réessayez.",
    exchange: "Google n’a pas accepté la connexion. Réessayez.",
    scope: "L’autorisation des e-mails n’a pas été cochée sur l’écran de Google. Réessayez et cochez-la.",
    no_refresh_token: "Google n’a pas donné d’accès durable. Réessayez.",
    other_account: "Vous avez choisi un autre Gmail que celui connecté. Pour en changer, déconnectez d’abord l’actuel.",
    cancelled: "La connexion avec Google a été annulée.",
    failed: "Impossible de se connecter à Google.",
  },
};
