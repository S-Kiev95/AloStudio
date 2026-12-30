import type { gmailMcp as es } from "../es/gmailMcp";
import type { Strings } from "../types";

export const gmailMcp: Strings<typeof es> = {
  title: "Gmail for the Agent",
  intro: "The Agent searches and reads the company's Gmail, including old emails that never went through AloStudio. The whole team uses it in the Agent's chat, in Fast mode. It doesn't bring emails into the Inbox: the Gmail channel does that.",
  connectedAs: "Connected to {email}",
  revoked: "Google no longer accepts this connection. If you don't connect it again within 7 days, it is forgotten, along with the chats that used it.",
  notInPlan: "This account no longer has this feature: the Agent isn't using the connection. You can disconnect it.",
  accessTitle: "What it can do",
  access: {
    read: "Search and read",
    write: "Search, read and write",
  },
  accessHint: {
    read: "It can't change anything in Gmail.",
    write: "Also drafts, labels and sending emails. It shows each change first, and does it only if the person who asked confirms it.",
  },
  disclosure: "Once connected, the whole team, operators included, can see any email in that account through the Agent. AloStudio reads the emails whenever somebody asks the Agent for something from Gmail. What it reads is sent to OpenAI, the Agent's AI, only to answer. The connection and the chats are stored encrypted. If you disconnect it, the connection and the chats that used Gmail are deleted.",
  tickBox: "On Google's screen, tick the box for the Gmail permission: it comes unticked.",
  connect: "Accept and connect Gmail",
  reconnect: "Accept and connect again",
  disconnect: "Disconnect",
  disconnectTitle: "Disconnect Gmail?",
  disconnectConfirm: "The Agent stops seeing the email, and everybody's Agent chats that used it are deleted. Nothing changes in Gmail.",
  connecting: "Connecting Gmail…",
  back: "Back to AloStudio",
  problems: {
    unavailable: "Gmail for the Agent isn't set up on this installation.",
    state: "The link expired or belonged to someone else. Try again.",
    exchange: "Google didn't accept the connection. Try again.",
    scope: "The email permission was left unticked on Google's screen. Try again and tick it.",
    no_refresh_token: "Google didn't give lasting access. Try again.",
    other_account: "You chose a different Gmail from the connected one. To change it, disconnect the current one first.",
    cancelled: "The connection with Google was cancelled.",
    failed: "Couldn't connect with Google.",
  },
};
