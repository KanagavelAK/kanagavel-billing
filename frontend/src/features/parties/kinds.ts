import type { PartyKind } from "./api";

export type PartyKindText = {
  path: string;
  title: string;
  singular: string;
  description: string;
  addLabel: string;
  contactLabel: string;
  emailLabel: string;
  emailHint?: string;
  empty: string;
};

export const PARTY_KINDS: Record<PartyKind, PartyKindText> = {
  companies: {
    path: "/companies",
    title: "Companies",
    singular: "company",
    description: "Customers you send bills to.",
    addLabel: "Add company",
    contactLabel: "Manager's name",
    emailLabel: "Manager's email",
    emailHint: "Signed bills will be emailed here.",
    empty: "No companies yet. Add the companies you bill.",
  },
  suppliers: {
    path: "/suppliers",
    title: "Suppliers",
    singular: "supplier",
    description: "Businesses you buy from (for purchase bills).",
    addLabel: "Add supplier",
    contactLabel: "Contact person",
    emailLabel: "Email",
    empty: "No suppliers yet. Add the businesses you buy from.",
  },
};
