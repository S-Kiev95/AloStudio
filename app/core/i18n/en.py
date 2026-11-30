"""English."""

MESSAGES: dict[str, str] = {
    "mail.greeting": "Hi {name},",
    "mail.signoff": "— AloStudio",
    "confirm.subject": "Confirm your email on AloStudio",
    "confirm.body": (
        "To confirm your email and start using AloStudio, click here:\n\n"
        "    {link}\n\n"
        "If you didn't create an account, you can ignore this email."
    ),
    "reset.subject": "Choose your AloStudio password",
    "reset.body": (
        "We got a request to choose a new password for your AloStudio account.\n"
        "Click here to choose it:\n\n"
        "    {link}\n\n"
        "The link expires in 6 hours. If you didn't ask for it, you can ignore this email:\n"
        "your password doesn't change."
    ),
    "invite.subject": "You were invited to {account} on AloStudio",
    "invite.body": (
        '{inviter} invited you to join the "{account}" account on AloStudio.\n\n'
        "To finish setting up your account and choose a password, click here:\n\n"
        "    {link}\n\n"
        "The link expires in 7 days. If you weren't expecting this invitation, you can ignore this email."
    ),
    "notif.subject.conversation_creation": "New conversation #{n}",
    "notif.subject.conversation_assignment": "Conversation #{n} was assigned to you",
    "notif.subject.assigned_conversation_new_message": "New message in conversation #{n}",
    "notif.subject.conversation_bot_handoff": "Conversation #{n} needs a person",
    "notif.subject.crm_activity_due": "The task \"{title}\" is due",
    "notif.subject.usage_limit": "Spend cap: {title}",
    "notif.subject.default": "New notification",
    "notif.lead.conversation_creation": "A new conversation was created in an inbox you belong to.",
    "notif.lead.conversation_assignment": "A conversation was assigned to you.",
    "notif.lead.assigned_conversation_new_message": (
        "You got a new message in a conversation assigned to you."
    ),
    "notif.lead.conversation_bot_handoff": (
        "The bot handed a conversation to the team: someone needs to reply."
    ),
    "notif.lead.crm_activity_due": "A task you own is due: {title}.",
    "notif.lead.usage_limit": "A monthly spend cap was reached: {title}. At 100 %, WhatsApp templates or the AI stop until next month or until you raise the cap.",
    "notif.lead.default": "You have a new notification on AloStudio.",
    "notif.body": (
        "{lead}\n\n"
        "See it here:\n\n"
        "    {link}\n\n"
        "You can choose which notifications you get by email in\n"
        "Settings → Notifications."
    ),
    "push.title.conversation_creation": "New conversation",
    "push.title.conversation_assignment": "Conversation assigned",
    "push.title.assigned_conversation_new_message": "New message",
    "push.title.participating_conversation_new_message": "New message",
    "push.title.conversation_mention": "You were mentioned",
    "push.title.sla_missed_first_response": "SLA missed",
    "push.title.sla_missed_next_response": "SLA missed",
    "push.title.sla_missed_resolution": "SLA missed",
    "push.title.conversation_bot_handoff": "A person is needed",
    "push.title.crm_activity_due": "Task due",
    "notif.lead.usage_limit_plan": "Your plan's AI cap: {title}. At 100 %, the AI goes on only with AI credit (taken automatically); without credit it stops until next month or until you move to a bigger plan.",
    "notif.lead.usage_limit_credit": "AI credit: {title}. It is running low or used up: without credit, the AI stops past the plan's cap. Add more in Billing.",
    "notif.lead.usage_limit_spike": "The AI spent far more today than usual: {title}. Check in Spend what is using it.",
    "push.title.usage_limit": "Spend cap",
    "push.title.default": "Notification",
    "push.body": "Conversation #{n}",
    "whatsapp.contact_fallback": "A contact",
    # A WhatsApp call in a conversation (F7)
    "calls.message": "WhatsApp call",
    # What Meta reads to both sides before recording a call (F7)
    "calls.default_purpose": "quality assurance and follow-up of your request",
    # Who said what, in a call's transcript
    "calls.speaker.business": "Operator",
    "calls.speaker.customer": "Customer",
    # Asking a customer whether the business may call them (F7)
    "calls.permission.request": "Can we call you on WhatsApp to help with your request?",
    "calls.permission.accepted": "Agreed to be called on WhatsApp (for 7 days)",
    "calls.permission.accepted_always": "Agreed to be called on WhatsApp (always)",
    "calls.permission.accepted_by_calling": "By calling, allowed a call back for 7 days",
    "calls.permission.rejected": "Does not want to be called on WhatsApp",
    # A call nobody answered (F7): what the customer reads, and the label
    # that marks the conversation to call back
    "calls.missed.reply": "Hi! We saw your call and couldn't take it. We'll call you back in a few minutes.",
    "calls.missed.label": "missed-call",
    # The voice AI that answers calls (F7 paso 3): the label of a
    # conversation it handed to a person, what it says first and the
    # private note it leaves when it hands over
    "calls.ai.label": "wants-a-person",
    "calls.ai.greeting": "Hi, thanks for calling {business}.",
    "calls.ai.disclaimer": "I'm an artificial intelligence assistant: what I tell you is for guidance only and is not binding.",
    "calls.speaker.ai": "Voice AI",
    "calls.ai.handoff_note": "The voice AI handed the call to a person.\nReason: {reason}\nSummary: {summary}",
    "calls.ai.transfer_live": "I'm putting you through to a person on the team now. Please hold the line for a moment.",
    "calls.ai.transfer_later": "A person on the team will contact you on this same WhatsApp as soon as possible.",
    # Why a conversation closed (F17): the default categories, and the
    # title of the private note a closing leaves
    "closing.default.answered": "Question answered",
    "closing.default.enrolled": "Signed up",
    "closing.default.not_interested": "Not interested",
    "closing.default.no_reply": "Customer didn't reply",
    "closing.default.spam": "Spam or wrong number",
    "closing.note_title": "Closing note",
    # Contact lifecycle (F17): the default stages, and the line a move
    # leaves in the conversation
    "lifecycle.default.new_lead.name": "New lead",
    "lifecycle.default.new_lead.description": "Wrote for the first time.",
    "lifecycle.default.hot_lead.name": "Hot lead",
    "lifecycle.default.hot_lead.description": "Wants to move forward.",
    "lifecycle.default.payment.name": "Payment",
    "lifecycle.default.payment.description": "Paying or about to pay.",
    "lifecycle.default.customer.name": "Customer",
    "lifecycle.default.customer.description": "Has bought.",
    "lifecycle.default.cold_lead.name": "Cold lead",
    "lifecycle.default.cold_lead.description": "Stopped answering or lost interest.",
    "lifecycle.activity": "{name} moved the contact to {stage}",
    "lifecycle.activity_cleared": "{name} took the contact out of their stage",
    "lifecycle.someone": "Someone",
    "decisions.priority_set": "The AI ({model}) set the priority to {level}",
    "decisions.priority_set_because": "The AI ({model}) set the priority to {level}: {reason}",
    "decisions.level.low": "Low",
    "decisions.level.medium": "Medium",
    "decisions.level.high": "High",
    "decisions.level.urgent": "Urgent",
}
