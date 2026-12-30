/**
 * Meta's own pages about paying for WhatsApp. Each business pays Meta with its
 * own payment method: AloStudio never pays for the messages nor charges them.
 *
 * The addresses come from Meta's documentation (Pricing on the WhatsApp
 * Business Platform, and step 6 of onboarding customers as a Tech Provider).
 * Don't link whatsappbusiness.com/products/platform-pricing: on 2026-12-29 it
 * still said that replies are free, and Meta charges them since 2026-10-01.
 */

/** Where the payment method is added. It asks to sign in to Meta. */
export const META_PAYMENT_METHODS_URL =
  "https://business.facebook.com/latest/billing_hub/payment_methods/";

/** How to add it, step by step, in the reader's language. */
export const META_PAYMENT_GUIDE_URL =
  "https://www.facebook.com/business/help/488291839463771";

/** What each message costs, by country and kind. */
export const META_WHATSAPP_RATES_URL =
  "https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing#rate-cards-and-volume-tiers";
