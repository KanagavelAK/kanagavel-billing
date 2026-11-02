import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, apiUpload } from "../../lib/api";

export type BillItem = {
  line_no: number;
  description: string;
  hsn_sac: string;
  qty: string | null;
  unit: string;
  rate: string | null;
  amount: string;
};

export type BillSummary = {
  id: number;
  fy: number;
  number: number;
  number_text: string;
  bill_date: string;
  company_id: number;
  company_name: string;
  total: string;
  status: "issued" | "cancelled";
  paid: string;
  balance: string;
  due_date: string;
  payment_status: "paid" | "part_paid" | "unpaid";
  /** The 15th after the bill month has come and money is still due. */
  due_now: boolean;
  overdue_days: number;
};

export type BillPayment = {
  id: number;
  paid_on: string;
  amount: string;
  mode: string;
  reference: string;
  notes: string;
};

export type BillEmail = {
  id: number;
  sent_at: string;
  to: string;
  cc: string;
  subject: string;
  attachments: string;
};

export type Bill = BillSummary & {
  company_address1: string;
  company_address2: string;
  company_address3: string;
  company_state_code: string;
  company_state_name: string;
  company_gstin: string;
  gst_rate: string;
  intra_state: boolean;
  subtotal: string;
  cgst: string;
  sgst: string;
  igst: string;
  amount_in_words: string;
  items: BillItem[];
  payments: BillPayment[];
  emails: BillEmail[];
  file_location: string;
  signed_copy_name: string;
  signed_copy_location: string;
  signed_copy_uploaded_at: string | null;
  pdf_name: string;
  pdf_location: string;
  can_delete: boolean;
};

export type BillInput = {
  company_id: number;
  bill_date: string;
  gst_rate: string;
  items: {
    description: string;
    hsn_sac: string;
    qty: string | null;
    unit: string;
    rate: string | null;
    amount: string | null;
  }[];
};

export type Numbering = { fy: number; next_number: number; last_used: number | null };
export type BillStats = { month_label: string; month_total: string; month_count: number };

export const excelUrl = (id: number) => `/api/bills/${id}/excel`;
export const signedCopyUrl = (id: number) => `/api/bills/${id}/signed-copy`;
export const pdfUrl = (id: number) => `/api/bills/${id}/pdf`;

export function useBillYears() {
  return useQuery({ queryKey: ["bills", "years"], queryFn: () => api<number[]>("/bills/years") });
}

export function useBills(fy: number | undefined) {
  return useQuery({
    queryKey: ["bills", "list", fy],
    queryFn: () => api<BillSummary[]>(`/bills?fy=${fy}`),
    enabled: fy !== undefined,
  });
}

export function useBill(id: number | undefined) {
  return useQuery({
    queryKey: ["bills", "one", id],
    queryFn: () => api<Bill>(`/bills/${id}`),
    enabled: id !== undefined,
  });
}

/** Next bill number for a financial year (the current one when ``fy`` is not given). */
export function useNumbering(fy: number | undefined, enabled = true) {
  return useQuery({
    queryKey: ["bills", "numbering", fy],
    queryFn: () => api<Numbering>(fy === undefined ? "/bills/numbering" : `/bills/numbering?fy=${fy}`),
    enabled,
  });
}

export function useBillStats() {
  return useQuery({ queryKey: ["bills", "stats"], queryFn: () => api<BillStats>("/bills/stats") });
}

/** Any change to bills refreshes every bill list, number and total. */
function useBillMutation<T, R>(mutationFn: (arg: T) => Promise<R>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["bills"] }),
  });
}

export function useSaveBill(id: number | undefined) {
  return useBillMutation((body: BillInput) =>
    id === undefined
      ? api<Bill>("/bills", { method: "POST", body })
      : api<Bill>(`/bills/${id}`, { method: "PUT", body }),
  );
}

export function useCancelBill() {
  return useBillMutation((id: number) => api<Bill>(`/bills/${id}/cancel`, { method: "POST" }));
}

export function useRestoreBill() {
  return useBillMutation((id: number) => api<Bill>(`/bills/${id}/restore`, { method: "POST" }));
}

export function useDeleteBill() {
  return useBillMutation((id: number) => api<null>(`/bills/${id}`, { method: "DELETE" }));
}

export function useSetNumbering() {
  return useBillMutation((body: { fy: number; next_number: number }) =>
    api<Numbering>("/bills/numbering", { method: "PUT", body }),
  );
}

export function useUploadSignedCopy() {
  return useBillMutation(({ id, file }: { id: number; file: File }) =>
    apiUpload<{ signed_copy_path: string }>(`/bills/${id}/signed-copy`, file),
  );
}

export function useRemoveSignedCopy() {
  return useBillMutation((id: number) => api<null>(`/bills/${id}/signed-copy`, { method: "DELETE" }));
}

export function useMakePdf() {
  return useBillMutation((id: number) =>
    api<{ pdf_name: string }>(`/bills/${id}/pdf`, { method: "POST" }),
  );
}

export type SendBillEmail = {
  to: string;
  cc: string;
  subject: string;
  body: string;
  attach_pdf: boolean;
  attach_signed_copy: boolean;
  attach_excel: boolean;
};

export function useSendBillEmail() {
  return useBillMutation(({ id, ...body }: SendBillEmail & { id: number }) =>
    api<BillEmail>(`/bills/${id}/email`, { method: "POST", body }),
  );
}
