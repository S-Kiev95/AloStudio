import type { tour as es } from "../es/tour";
import type { Strings } from "../types";

export const tour: Strings<typeof es> = {
  open: "Rundgang ansehen",
  step: "{at} von {total}",
  welcome: {
    title: "Willkommen bei AloStudio",
    titleNamed: "Willkommen bei AloStudio, {name}",
    text: "In einer Minute zeigen wir dir, wo das Wichtigste ist. Wenn du es lieber später ansiehst, findest du den Rundgang oben rechts in deinem Benutzermenü.",
    start: "Zeig es mir",
    later: "Nicht jetzt",
  },
  menu: "Diese Schaltfläche öffnet das Menü mit allen Bereichen.",
  calendar: "Plane Beiträge für deine Netzwerke und sieh, welche schon veröffentlicht sind.",
  agent: "Sag in deinen Worten, was du brauchst, zum Beispiel eine Unterhaltung finden oder einen Beitrag vorbereiten. Bevor etwas geändert wird, siehst du es und bestätigst es.",
  conversations: "Hier kommen die Nachrichten aus WhatsApp, Instagram, Messenger und allen weiteren Kanälen an, die du verbindest. Du beantwortest alles an einem Ort.",
  crm: "Deine Kontakte, laufende Verkäufe, Aufgaben und der Terminkalender.",
  settings: "Verbinde deine Kanäle, hol dein Team dazu und richte die KI ein, die deinen Kunden antwortet.",
  settingsAgent: "Dein Profil, die Sprache und welche Benachrichtigungen du bekommst.",
  help: "Du findest etwas nicht? Frag hier, und du wirst Schritt für Schritt hingeführt.",
  ready: {
    title: "Fertig, du kennst das Wichtigste",
    connect: "Der erste Schritt ist, einen Kanal zu verbinden: Dann kommen die ersten Nachrichten an.",
    again: "Du kannst den Rundgang jederzeit über dein Benutzermenü wiederholen.",
    connectButton: "Kanal verbinden",
    explore: "Selbst umsehen",
  },
  back: "Zurück",
  next: "Weiter",
  close: "Rundgang verlassen",
};
