export const VALID_PAGES = [
    "home",
    "verify",
    "results",
    "pricing",
    "login",
    "register",
    "forgot-password",
    "reset-password",
    "confirm-email",
    "profile",
    "about",
    "contact",
    "privacy",
    "terms",
    "payment",
    "payment-success",
    "not-found",
] as const;

export type Page = typeof VALID_PAGES[number];

export type PaidPlan = "Premium" | "Premium Plus";
