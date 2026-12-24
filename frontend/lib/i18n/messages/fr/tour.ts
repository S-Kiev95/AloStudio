import type { tour as es } from "../es/tour";
import type { Strings } from "../types";

export const tour: Strings<typeof es> = {
  open: "Voir la visite guidée",
  step: "{at} sur {total}",
  welcome: {
    title: "Bienvenue sur AloStudio",
    titleNamed: "Bienvenue sur AloStudio, {name}",
    text: "En une minute, nous vous montrons où se trouve l’essentiel. Si vous préférez la voir plus tard, la visite reste dans votre menu utilisateur, en haut à droite.",
    start: "C’est parti",
    later: "Pas maintenant",
  },
  menu: "Ce bouton ouvre le menu, avec toutes les sections.",
  calendar: "Programmez des publications pour vos réseaux et voyez celles qui sont déjà parties.",
  agent: "Demandez avec vos mots, par exemple de trouver une conversation ou de préparer une publication. Avant toute modification, il vous la montre pour que vous confirmiez.",
  conversations: "Les messages de WhatsApp, Instagram, Messenger et des autres canaux que vous connectez arrivent ici. Vous répondez à tout au même endroit.",
  crm: "Vos contacts, les ventes en cours, les tâches et l’agenda des rendez-vous.",
  settings: "Connectez vos canaux, ajoutez votre équipe et préparez l’IA qui répond à vos clients.",
  settingsAgent: "Votre profil, la langue et les notifications que vous recevez.",
  help: "Vous ne trouvez pas quelque chose ? Demandez ici et laissez-vous guider à l’écran.",
  ready: {
    title: "Voilà, vous connaissez l’essentiel",
    connect: "La première étape est de connecter un canal : les messages commencent alors à arriver.",
    again: "Vous pouvez refaire cette visite quand vous voulez depuis votre menu utilisateur.",
    connectButton: "Connecter un canal",
    explore: "Découvrir par moi-même",
  },
  back: "Retour",
  next: "Suivant",
  close: "Quitter la visite",
};
