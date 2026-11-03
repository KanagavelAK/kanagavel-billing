import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api } from "../../lib/api";

export type Period = { start: string; end: string };

export type GstMonth = {
  month: string;
  label: string;
  future: boolean;
  sales_taxable: string;
  sales_cgst: string;
  sales_sgst: string;
  sales_igst: string;
  sales_gst: string;
  purchase_taxable: string;
  purchase_cgst: string;
  purchase_sgst: string;
  purchase_igst: string;
  purchase_gst_only: string;
  purchase_gst: string;
  credit_brought: string;
  payable: string;
  credit_carried: string;
};

export type GstYear = {
  fy: number;
  months: GstMonth[];
  sales_gst: string;
  purchase_gst: string;
  payable: string;
  current_month: string;
};

export type SalesRow = {
  id: number;
  number_text: string;
  bill_date: string;
  company_id: number;
  company_name: string;
  company_gstin: string;
  taxable: string;
  cgst: string;
  sgst: string;
  igst: string;
  total: string;
  balance: string;
  cancelled: boolean;
};

export type PurchaseRow = {
  id: number;
  bill_number: string;
  bill_date: string;
  supplier_id: number;
  supplier_name: string;
  supplier_gstin: string;
  taxable: string;
  cgst: string;
  sgst: string;
  igst: string;
  other_charges: string;
  total: string;
  balance: string;
};

/** The register as a PDF to print, with the same period and search as on the page. */
export const registerPdfUrl = (register: "sales" | "purchases", period: Period, search: string) =>
  `/api/reports/${register}/pdf?${new URLSearchParams({ ...period, search: search.trim() })}`;

export type MonthTotal = { month: string; label: string; total: string };

export type PartyRow = {
  id: number;
  name: string;
  bills: number;
  total: string;
  gst: string;
  share: number;
  outstanding: string;
  avg_days_to_pay: number | null;
};

export type PartyAnalysis = {
  total: string;
  bills: number;
  outstanding: string;
  parties: PartyRow[];
  monthly: MonthTotal[];
};

export type PartyHistory = {
  id: number;
  name: string;
  gstin: string;
  state_code: string;
  bills: number;
  total: string;
  gst: string;
  outstanding: string;
  avg_days_to_pay: number | null;
  monthly: MonthTotal[];
  bill_list: {
    id: number;
    number: string;
    bill_date: string;
    total: string;
    gst: string;
    balance: string;
    days_to_pay: number | null;
  }[];
};

/** "customers" (companies we bill) or "suppliers". */
export type Side = "customers" | "suppliers";

const range = ({ start, end }: Period) => `start=${start}&end=${end}`;

export function useGstYear(fy: number | undefined) {
  return useQuery({
    queryKey: ["reports", "gst", fy],
    queryFn: () => api<GstYear>(`/reports/gst?fy=${fy}`),
    enabled: fy !== undefined,
    placeholderData: keepPreviousData,
    staleTime: 0, // always fresh: bills may have changed on another page
  });
}

/** Financial years to choose from, newest first (future ones when bills are dated ahead). */
export function useReportYears() {
  return useQuery({ queryKey: ["reports", "years"], queryFn: () => api<number[]>("/reports/years"), staleTime: 0 });
}

export function useSalesRegister(period: Period) {
  return useQuery({
    queryKey: ["reports", "sales", period],
    queryFn: () => api<SalesRow[]>(`/reports/sales?${range(period)}`),
    placeholderData: keepPreviousData,
    staleTime: 0, // always fresh: bills may have changed on another page
  });
}

export function usePurchaseRegister(period: Period) {
  return useQuery({
    queryKey: ["reports", "purchases", period],
    queryFn: () => api<PurchaseRow[]>(`/reports/purchases?${range(period)}`),
    placeholderData: keepPreviousData,
    staleTime: 0, // always fresh: bills may have changed on another page
  });
}

export function usePartyAnalysis(side: Side, period: Period) {
  return useQuery({
    queryKey: ["reports", side, period],
    queryFn: () => api<PartyAnalysis>(`/reports/${side}?${range(period)}`),
    placeholderData: keepPreviousData,
    staleTime: 0, // always fresh: bills may have changed on another page
  });
}

export function usePartyHistory(side: Side, id: number, period: Period) {
  return useQuery({
    queryKey: ["reports", side, id, period],
    queryFn: () => api<PartyHistory>(`/reports/${side}/${id}?${range(period)}`),
    placeholderData: keepPreviousData,
    staleTime: 0, // always fresh: bills may have changed on another page
  });
}
