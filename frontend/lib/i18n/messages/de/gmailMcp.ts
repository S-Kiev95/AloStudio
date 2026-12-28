import type { gmailMcp as es } from "../es/gmailMcp";
import type { Strings } from "../types";

export const gmailMcp: Strings<typeof es> = {
  title: "Gmail für den Agent",
  intro: "Der Agent sucht und liest im Gmail des Unternehmens, auch alte E-Mails, die nie über AloStudio liefen. Das ganze Team nutzt das im Chat des Agents, im Fast-Modus. Er holt keine E-Mails in den Posteingang: Dafür gibt es den Kanal Gmail.",
  connectedAs: "Verbunden mit {email}",
  revoked: "Google akzeptiert diese Verbindung nicht mehr. Wenn du sie nicht innerhalb von 7 Tagen neu verbindest, wird sie vergessen, samt den Chats, die sie genutzt haben.",
  notInPlan: "Dieses Konto hat diese Funktion nicht mehr: Der Agent nutzt die Verbindung nicht. Du kannst sie trennen.",
  accessTitle: "Was er darf",
  access: {
    read: "Suchen und lesen",
    write: "Suchen, lesen und schreiben",
  },
  accessHint: {
    read: "Er kann in Gmail nichts ändern.",
    write: "Auch Entwürfe, Labels und E-Mails senden. Er zeigt jede Änderung vorher und macht sie nur, wenn die Person, die darum gebeten hat, sie bestätigt.",
  },
  disclosure: "Nach dem Verbinden kann das ganze Team, auch die Operatoren, über den Agent jede E-Mail dieses Kontos sehen. AloStudio liest die E-Mails, sobald jemand den Agent nach etwas aus Gmail fragt. Was er liest, geht an OpenAI, die KI des Agents, nur um zu antworten. Die Verbindung und die Chats werden verschlüsselt gespeichert. Wenn du es trennst, werden die Verbindung und die Chats, die Gmail genutzt haben, gelöscht.",
  tickBox: "Kreuze auf dem Google-Bildschirm das Kästchen für die Gmail-Berechtigung an: Es ist nicht vorausgewählt.",
  connect: "Akzeptieren und Gmail verbinden",
  reconnect: "Akzeptieren und neu verbinden",
  disconnect: "Trennen",
  disconnectTitle: "Gmail trennen?",
  disconnectConfirm: "Der Agent sieht die E-Mails nicht mehr, und seine Chats, die sie genutzt haben, werden für das ganze Team gelöscht. In Gmail ändert sich nichts.",
  connecting: "Gmail wird verbunden…",
  back: "Zurück zu AloStudio",
  problems: {
    unavailable: "Gmail für den Agent ist in dieser Installation nicht eingerichtet.",
    state: "Der Link ist abgelaufen oder gehörte jemand anderem. Versuch es noch einmal.",
    exchange: "Google hat die Verbindung nicht angenommen. Versuch es noch einmal.",
    scope: "Auf dem Google-Bildschirm wurde die E-Mail-Berechtigung nicht angekreuzt. Versuch es noch einmal und kreuze sie an.",
    no_refresh_token: "Google hat keinen dauerhaften Zugriff gewährt. Versuch es noch einmal.",
    other_account: "Du hast ein anderes Gmail gewählt als das verbundene. Um es zu wechseln, trenne zuerst das jetzige.",
    cancelled: "Die Verbindung mit Google wurde abgebrochen.",
    failed: "Verbindung mit Google nicht möglich.",
  },
};
