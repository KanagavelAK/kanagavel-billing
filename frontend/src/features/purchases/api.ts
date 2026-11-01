import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, apiUpload } from "../../lib/api";
import type { PaymentInput } from "../payments/api";

/** A supplier's bill as typed in from the paper copy (amounts as text, e.g. "10000.50"). */
export type PurchaseInput = {
  supplier_id: number;
  bill_number: string;
  bill_date: string;
  due_date: string | null;
  description: string;
  taxable: string;
  gst_rate: string;
  cgst: string;
  sgst: string;
  igst: string;
  other_charges: string;
  notes: string;
};

export type PurchaseSummary = {
  id: number;
  fy: number;
  supplier_id: number;
  supplier_name: string;
  bill_number: string;
  bill_date: string;
  due_date: string | null;
  description: string;
  taxable: string;
  cgst: string;
  sgst: string;
  igst: string;
  total: string;
  paid: string;
  balance: string;
  payment_status: "paid" | "part_paid" | "unpaid";
  overdue_days: number;
  has_scan: boolean;
};

export type PurchasePayment = {
  id: number;
  paid_on: string;
  amount: string;
  mode: string;
  reference: string;
  notes: string;
};

export type Purchase = PurchaseSummary & {
  supplier_gstin: string;
  supplier_state_code: string;
  intra_state: boolean;
  gst_rate: string;
  other_charges: string;
  notes: string;
  payments: PurchasePayment[];
  scan_name: string;
  scan_location: string;
  scan_uploaded_at: string | null;
  created_at: string;
  updated_at: string;
};

export type OwedSummary = {
  bill_count: number;
  total: string;
  overdue_count: number;
  suppliers: { supplier_id: number; supplier_name: string; bills: number; balance: string; overdue: boolean }[];
};

/** Only the GST amount of a paper bill: counts as GST credit, never as money owed. */
export type GstEntry = {
  id: number;
  fy: number;
  entry_date: string;
  amount: string;
  note: string;
  has_scan: boolean;
};

export type GstEntryInput = { entry_date: string; amount: string; note: string };

export const scanUrl = (id: number) => `/api/purchases/${id}/scan`;
export const gstEntryScanUrl = (id: number) => `/api/purchase-gst/${id}/scan`;

export function usePurchaseYears() {
  return useQuery({ queryKey: ["purchases", "years"], queryFn: () => api<number[]>("/purchases/years") });
}

export function usePurchases(fy: number | undefined) {
  return useQuery({
    queryKey: ["purchases", "list", fy],
    queryFn: () => api<PurchaseSummary[]>(`/purchases?fy=${fy}`),
    enabled: fy !== undefined,
  });
}

export function usePurchase(id: number | undefined) {
  return useQuery({
    queryKey: ["purchases", "one", id],
    queryFn: () => api<Purchase>(`/purchases/${id}`),
    enabled: id !== undefined,
  });
}

export function useOwed() {
  return useQuery({ queryKey: ["purchases", "owed"], queryFn: () => api<OwedSummary>("/purchases/owed") });
}

/** Any change refreshes every purchase list, bill and the amount owed. */
function usePurchaseMutation<T, R>(mutationFn: (arg: T) => Promise<R>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["purchases"] }),
  });
}

export function useSavePurchase(id: number | undefined) {
  return usePurchaseMutation((body: PurchaseInput) =>
    id === undefined
      ? api<Purchase>("/purchases", { method: "POST", body })
      : api<Purchase>(`/purchases/${id}`, { method: "PUT", body }),
  );
}

export function useDeletePurchase() {
  return usePurchaseMutation((id: number) => api<null>(`/purchases/${id}`, { method: "DELETE" }));
}

export function useUploadScan() {
  return usePurchaseMutation(({ id, file }: { id: number; file: File }) =>
    apiUpload<{ scan_path: string }>(`/purchases/${id}/scan`, file),
  );
}

export function useRemoveScan() {
  return usePurchaseMutation((id: number) => api<null>(`/purchases/${id}/scan`, { method: "DELETE" }));
}

export function useRecordPurchasePayment() {
  return usePurchaseMutation(({ billId, ...body }: PaymentInput & { billId: number }) =>
    api<PurchasePayment>(`/purchases/${billId}/payments`, { method: "POST", body }),
  );
}

export function useDeletePurchasePayment() {
  return usePurchaseMutation((id: number) => api<null>(`/purchases/payments/${id}`, { method: "DELETE" }));
}

export function useGstEntries(params: { fy: number } | { start: string; end: string }) {
  const query = new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)]));
  return useQuery({
    queryKey: ["purchases", "gst-only", params],
    queryFn: () => api<GstEntry[]>(`/purchase-gst?${query}`),
  });
}

export function useSaveGstEntry() {
  return usePurchaseMutation(({ id, ...body }: GstEntryInput & { id?: number }) =>
    id === undefined
      ? api<GstEntry>("/purchase-gst", { method: "POST", body })
      : api<GstEntry>(`/purchase-gst/${id}`, { method: "PUT", body }),
  );
}

export function useDeleteGstEntry() {
  return usePurchaseMutation((id: number) => api<null>(`/purchase-gst/${id}`, { method: "DELETE" }));
}

/** One old bill: its entry, then its file. If the file is refused, no half-saved entry stays. */
export function useSaveOldBill() {
  return usePurchaseMutation(async ({ file, ...body }: GstEntryInput & { file: File }) => {
    const entry = await api<GstEntry>("/purchase-gst", { method: "POST", body });
    try {
      return await apiUpload<GstEntry>(`/purchase-gst/${entry.id}/scan`, file);
    } catch (err) {
      await api<null>(`/purchase-gst/${entry.id}`, { method: "DELETE" }).catch(() => null);
      throw err;
    }
  });
}
