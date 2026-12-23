import type { settingsMcp as es } from "../es/settingsMcp";
import type { Strings } from "../types";

export const settingsMcp: Strings<typeof es> = {
  rotateConfirm: "Rotate the token \"{name}\"? Clients using the current one will fail immediately.",
  deleteConfirm: "Delete the token \"{name}\"?",
  lastUsed: "Last used {when}",
  new: "New token",
  intro: "Use these tokens to automate your account and connect the AI agent, n8n, the CLI or other external tools to AloStudio through the API and the MCP server. Each token is tied to this account with read, write or admin scope.",
  edit: "Edit token",
  loadFailed: "Couldn't load the tokens. Is your account an administrator?",
  empty: "No tokens yet.",
  rotateFailed: "Couldn't rotate.",
  neverUsed: "Never used",
  saveNow: "Save it now",
  shownOnce: "This token is only shown once. If you lose it, you'll have to rotate it to generate a new one.",
  copied: "Copied",
  copy: "Copy",
  holdNamed: "Hold to show: {label}",
  hideNamed: "Hide: {label}",
  copyFailed: "Could not copy",
  saveFailed: "Couldn't save the token.",
  namePlaceholder: "E.g. support-agent",
  permissions: "Permissions",
  generate: "Generate token",
  scopes: {
    read: "Read",
    operate: "Operate",
    write: "Write",
    admin: "Admin",
  },
  scopeHints: {
    read: "Can only read conversations, contacts, posts, etc.",
    operate: "Replies to conversations, notes, contacts, receivables and appointments (no publishing or campaigns).",
    write: "Can create and change things (reply, label, publish).",
    admin: "Full access, same as an administrator.",
  },
  privacyNotice: "Every query made with a token sends those messages or contacts to the external service using it. Grant the minimum scope needed and rotate the token whenever in doubt.",
};
