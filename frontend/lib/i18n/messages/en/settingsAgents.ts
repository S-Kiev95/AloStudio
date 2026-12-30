import type { settingsAgents as es } from "../es/settingsAgents";
import type { Strings } from "../types";

export const settingsAgents: Strings<typeof es> = {
  nameEmailRequired: "Name and email are required.",
  inviteFailed: "Couldn't send the invitation.",
  invite: "Invite operator",
  role: "Role",
  roles: {
    agent: "Operator",
    administrator: "Administrator",
  },
  inviteNote: "They'll get an email with a link to set their password.",
  sendInvite: "Send invitation",
  extraUserTitle: "Your plan includes {included} users",
  extraUserConfirm:
    "With this invitation there will be {people}: {extra} extra, {total} per month. It goes on your next invoice, with this month's share if any applies.",
  extraUserAccept: "Accept and invite",
  loadFailed: "Couldn't load the operators.",
  empty: "There are no operators in this account yet.",
  roleFailed: "Couldn't change the role.",
  removeFromAccount: "Remove from account",
  removeConfirm:
    "Remove {name} from the account? Their conversations become unassigned and the API keys they created stop working.",
  removeNamed: "Remove {name}",
  invited: "We sent an invitation to {email}. The link expires once they set their password.",
};
