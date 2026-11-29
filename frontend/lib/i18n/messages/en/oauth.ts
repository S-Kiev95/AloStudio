import type { oauth as es } from "../es/oauth";
import type { Strings } from "../types";

export const oauth: Strings<typeof es> = {
  scope: {
    readPosts: "See your posts, channels and analytics",
    readConversations: "See conversations and contacts",
    writePosts: "Schedule and delete posts",
    writeConversations: "Reply to and organize conversations",
    operateConversations: "Reply to conversations in your inboxes, contacts, opportunities and appointments",
    adminWrite: "Publish to social networks, create campaigns, manage products and labels",
  },
  cannotAuthorize: "Can't authorize",
  invalidRequest: "The app's request isn't valid.",
  backToApp: "Back to AloStudio",
  createdBy: "Created by",
  selfRegistered: "This app registered itself and chose its own name. Continue only if you recognise {host}.",
  willBeAbleTo: "It will be able to:",
  whichAccount: "Which account?",
  roleNotAllowed: "Your role in this account doesn't allow granting this access",
  sendFailed: "Couldn't send your answer.",
  authorize: "Authorize",
  wantsAccess: "{app} wants to access your AloStudio account",
  privacyTitle: "Your data is sent to {app}",
  privacyNotice: "Messages and contacts queried by this assistant are processed by {app}'s provider under your own subscription and privacy policy. On personal plans, disable model training on your conversations.",
  redirectNote: "It will take you to {host}. You can revoke access anytime in Settings → OAuth apps.",
};
