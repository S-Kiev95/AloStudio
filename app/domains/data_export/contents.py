"""What an account's data export holds (F19, multitenant paso 5).

One CSV per table with every row of the account, in a folder per area
(:data:`SHEETS`). A table goes whole (all its columns but ``drop``) or,
where secrets or internals live next to the data, with only some columns
(``columns``). Whatever a sheet says, a column whose name looks like a
secret (:data:`SECRET`) or that holds a vector is never written.

Every table of the database is either a sheet or in :data:`NOT_EXPORTED`
with the reason, and a test fails on a new table that is in neither: whoever
adds one decides whether it leaves with the account's data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Never written, whatever a sheet says.
SECRET = re.compile(
    r"token|secret|password|otp|api_key|private_key|credential|encrypted", re.IGNORECASE
)


@dataclass(frozen=True)
class Sheet:
    """A table in the export: ``path`` inside the ZIP, ``table`` in the
    database."""

    path: str
    table: str
    # Only these columns; empty: all of them but ``drop``.
    columns: tuple[str, ...] = ()
    drop: tuple[str, ...] = ()
    # A table without ``account_id``: its rows whose ``via[0]`` is the
    # ``via[2]`` of one of the account's rows in the table ``via[1]``.
    via: tuple[str, str, str] | None = None
    # The column that says whose row it is (the account's own: ``id``).
    account_column: str = "account_id"
    # The column with a stored file (a URL or an object key): copied to
    # ``files/`` next to the CSV when the export takes the files.
    file: str | None = None
    # The column with the file's name, when the table keeps it.
    file_name: str | None = None

    @property
    def folder(self) -> str:
        return self.path.rsplit("/", 1)[0]


SHEETS: tuple[Sheet, ...] = (
    # The account and its team. Users and inboxes keep credentials next to
    # the data: only the columns that say who or what they are.
    Sheet(
        "account/account.csv",
        "accounts",
        columns=("id", "name", "locale", "domain", "support_email", "status", "created_at", "updated_at"),
        account_column="id",
    ),
    Sheet(
        "account/users.csv",
        "users",
        columns=("id", "name", "display_name", "email", "job_title", "created_at"),
        via=("id", "account_users", "user_id"),
    ),
    Sheet(
        "account/account_users.csv",
        "account_users",
        columns=(
            "id", "user_id", "role", "inviter_id", "active_at", "availability", "auto_offline",
            "created_at", "updated_at",
        ),
    ),
    Sheet("account/teams.csv", "teams"),
    Sheet("account/team_members.csv", "team_members", via=("team_id", "teams", "id")),
    Sheet(
        "account/inboxes.csv",
        "inboxes",
        columns=(
            "id", "name", "channel_type", "business_name", "email_address", "greeting_enabled",
            "greeting_message", "working_hours_enabled", "out_of_office_message", "timezone",
            "csat_survey_enabled", "created_at", "updated_at",
        ),
    ),
    Sheet("account/inbox_members.csv", "inbox_members", via=("inbox_id", "inboxes", "id")),
    Sheet("account/working_hours.csv", "working_hours"),
    Sheet("account/labels.csv", "labels"),
    Sheet("account/custom_attribute_definitions.csv", "custom_attribute_definitions"),
    Sheet("account/canned_responses.csv", "canned_responses"),
    Sheet("account/macros.csv", "macros"),
    Sheet("account/automation_rules.csv", "automation_rules"),
    Sheet("account/email_templates.csv", "email_templates"),
    Sheet("account/email_signatures.csv", "email_signatures"),
    # What external AI assistants did through the MCP (the privacy policy
    # says it is recorded).
    Sheet("account/mcp_audit_logs.csv", "mcp_audit_logs"),
    # Contacts
    Sheet("contacts/contacts.csv", "contacts"),
    Sheet("contacts/contact_inboxes.csv", "contact_inboxes", via=("contact_id", "contacts", "id")),
    Sheet("contacts/notes.csv", "notes"),
    Sheet("contacts/contact_lifecycles.csv", "contact_lifecycles"),
    Sheet("contacts/contact_lifecycle_changes.csv", "contact_lifecycle_changes"),
    Sheet("contacts/companies.csv", "crm_companies"),
    # Conversations
    Sheet("conversations/conversations.csv", "conversations"),
    Sheet(
        "conversations/conversation_labels.csv",
        "conversation_labels",
        via=("conversation_id", "conversations", "id"),
    ),
    Sheet("conversations/messages.csv", "messages"),
    Sheet("conversations/scheduled_messages.csv", "scheduled_messages"),
    Sheet("conversations/polls.csv", "polls"),
    Sheet("conversations/poll_answers.csv", "poll_answers"),
    # Where Meta keeps each form (its Flow ids) is plumbing, not the form.
    Sheet("conversations/forms.csv", "whatsapp_forms", drop=("meta_flows",)),
    Sheet("conversations/form_responses.csv", "whatsapp_form_responses"),
    # The flows (F25), what each version said and who went through them.
    Sheet("conversations/flows.csv", "flows"),
    Sheet("conversations/flow_versions.csv", "flow_versions"),
    Sheet("conversations/flow_runs.csv", "flow_runs"),
    Sheet("conversations/flow_steps.csv", "flow_steps"),
    Sheet("conversations/attachments.csv", "attachments", file="external_url"),
    Sheet("conversations/csat_survey_responses.csv", "csat_survey_responses"),
    Sheet("conversations/conversation_closings.csv", "conversation_closings"),
    # A call's WebRTC session descriptions are plumbing, not the call.
    Sheet("conversations/calls.csv", "calls", drop=("sdp_offer", "sdp_answer")),
    Sheet("conversations/instagram_comments.csv", "instagram_comments"),
    Sheet("conversations/instagram_raffles.csv", "instagram_raffles"),
    Sheet("conversations/instagram_raffle_entries.csv", "instagram_raffle_entries"),
    Sheet("conversations/campaigns.csv", "campaigns"),
    # CRM
    Sheet("crm/pipelines.csv", "crm_pipelines"),
    Sheet("crm/stages.csv", "crm_stages", via=("pipeline_id", "crm_pipelines", "id")),
    Sheet("crm/opportunities.csv", "crm_opportunities"),
    Sheet("crm/activities.csv", "crm_activities"),
    Sheet("crm/complaints.csv", "complaints"),
    Sheet("crm/payments.csv", "crm_payments"),
    Sheet("crm/installments.csv", "crm_installments"),
    Sheet("crm/payment_allocations.csv", "crm_payment_allocations"),
    Sheet("crm/products.csv", "products"),
    Sheet("crm/appointments.csv", "appointments"),
    Sheet("crm/quotes.csv", "crm_quotes"),
    Sheet("crm/quote_items.csv", "crm_quote_items", via=("quote_id", "crm_quotes", "id")),
    # Knowledge base (F19): the documents, who may read them, the text read
    # from them and who searched what.
    Sheet("knowledge/bases.csv", "knowledge_bases"),
    Sheet("knowledge/base_grants.csv", "knowledge_base_grants", via=("base_id", "knowledge_bases", "id")),
    Sheet("knowledge/documents.csv", "knowledge_documents", file="file_url", file_name="filename"),
    Sheet("knowledge/grants.csv", "knowledge_grants", via=("document_id", "knowledge_documents", "id")),
    Sheet("knowledge/pieces.csv", "knowledge_chunks"),
    Sheet("knowledge/queries.csv", "knowledge_queries"),
    # Help center
    Sheet("help_center/portals.csv", "portals", drop=("ssl_settings",)),
    Sheet("help_center/categories.csv", "categories"),
    Sheet("help_center/articles.csv", "articles"),
    # Publishing
    Sheet("publishing/publications.csv", "publications"),
    Sheet("publishing/publication_targets.csv", "publication_targets"),
    Sheet("publishing/publication_sets.csv", "publication_sets"),
    Sheet("publishing/autoposts.csv", "publishing_autoposts"),
    Sheet("publishing/signatures.csv", "publishing_signatures"),
    Sheet("publishing/plugs.csv", "publishing_plugs"),
    Sheet("publishing/media.csv", "media_assets", file="key", file_name="filename"),
    Sheet("publishing/instagram_posts.csv", "instagram_posts"),
    Sheet(
        "publishing/instagram_post_products.csv",
        "instagram_post_products",
        via=("post_id", "instagram_posts", "id"),
    ),
    Sheet("publishing/instagram_comment_replies.csv", "instagram_comment_replies"),
    Sheet("publishing/instagram_post_autoreplies.csv", "instagram_post_autoreplies"),
    Sheet(
        "publishing/instagram_post_comment_replies.csv",
        "instagram_post_comment_replies",
        via=("post_id", "instagram_posts", "id"),
    ),
)

# Why a table stays out.
CREDENTIALS = "tokens, keys and passwords of the account or of connected services"
DERIVED = "rebuilt from what is exported, or a copy of a provider's data"
BILLING = "billing: Polar keeps the invoices and Gastos shows the spend"
PERSONAL = "each person's own state in the panel"
SETTINGS = "how the panel or a channel behaves, with no customer data"
OPERATIONAL = "the system's own bookkeeping"
INSTALLATION = "the installation's, not an account's"

NOT_EXPORTED: dict[str, str] = {
    "access_tokens": CREDENTIALS,
    "agent_bots": CREDENTIALS,
    "channel_api": CREDENTIALS,
    "channel_email": CREDENTIALS,
    "channel_facebook_pages": CREDENTIALS,
    "channel_instagram": CREDENTIALS,
    "channel_sms": CREDENTIALS,
    "channel_telegram": CREDENTIALS,
    "channel_twilio_sms": CREDENTIALS,
    "channel_web_widgets": CREDENTIALS,
    "channel_whatsapp": CREDENTIALS,
    "conversion_datasets": CREDENTIALS,
    "gmail_mcp_links": CREDENTIALS,
    "google_calendar_links": CREDENTIALS,
    "integrations_hooks": CREDENTIALS,
    "mcp_tokens": CREDENTIALS,
    "notification_subscriptions": CREDENTIALS,
    "oauth_applications": CREDENTIALS,
    "oauth_authorization_codes": CREDENTIALS,
    "oauth_tokens": CREDENTIALS,
    "publishing_channels": CREDENTIALS,
    "webhooks": CREDENTIALS,
    "ad_insights": DERIVED,
    "ai_replies": DERIVED,
    "article_embeddings": DERIVED,
    "channel_metric_snapshots": DERIVED,
    "conversation_decisions": DERIVED,
    "conversation_human_decisions": DERIVED,
    "forecasts": DERIVED,
    "google_calendar_events": DERIVED,
    # The knowledge graph (F12): rebuilt from the documents and products.
    "knowledge_link_states": DERIVED,
    "knowledge_links": DERIVED,
    "mentions": DERIVED,
    "message_embeddings": DERIVED,
    "reporting_events": DERIVED,
    "account_subscriptions": BILLING,
    "billing_events": BILLING,
    "credit_month_usages": BILLING,
    "credit_purchases": BILLING,
    "usage_limits": BILLING,
    "usage_records": BILLING,
    "whatsapp_cost_days": BILLING,
    "agent_messages": PERSONAL,
    "agent_threads": PERSONAL,
    "custom_views": PERSONAL,
    "notification_settings": PERSONAL,
    "notifications": PERSONAL,
    "agent_bot_inboxes": SETTINGS,
    "assignment_policies": SETTINGS,
    "call_inbox_settings": SETTINGS,
    "closing_settings": SETTINGS,
    "complaint_settings": SETTINGS,
    "conversion_settings": SETTINGS,
    "decision_settings": SETTINGS,
    "handoff_rules": SETTINGS,
    "inbox_assignment_policies": SETTINGS,
    "instagram_channel_settings": SETTINGS,
    "lifecycle_settings": SETTINGS,
    "conversation_participants": OPERATIONAL,
    "conversation_priority_owners": OPERATIONAL,
    "conversion_events": OPERATIONAL,
    "data_exports": OPERATIONAL,
    # What it sent is in the messages.
    "instagram_comment_sends": OPERATIONAL,
    "instagram_post_containers": OPERATIONAL,
    "publishing_plug_runs": OPERATIONAL,
    "webhook_dead_letters": OPERATIONAL,
    "publishing_channel_posts": DERIVED,
    "installation_configs": INSTALLATION,
    "guardian_reports": INSTALLATION,
    "guardian_actions": INSTALLATION,
}


__all__ = ["NOT_EXPORTED", "SECRET", "SHEETS", "Sheet"]
