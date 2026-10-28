import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../lib/api";

export const PAYMENT_MODES = ["Bank transfer", "UPI", "Cheque", "Cash", "Other"] as const;

export type PaymentInput = {
  paid_on: string;
  amount: string;
  mode: (typeof PAYMENT_MODES)[number];
  reference: string;
  notes: string;
};

export type OpenBill = {
  id: number;
  fy: number;
  number_text: string;
  bill_date: string;
  company_id: number;
  company_name: string;
  total: string;
  paid: string;
  balance: string;
  due_date: string;
  due_now: boolean;
  overdue_days: number;
};

export type PaymentSummary = {
  unpaid_count: number;
  unpaid_total: string;
  due_count: number;
  due_total: string;
  due_bills: OpenBill[];
};

export type ReceivedPayment = PaymentInput & {
  id: number;
  bill_id: number;
  bill_number_text: string;
  fy: number;
  company_name: string;
};

export function usePaymentSummary() {
  return useQuery({
    queryKey: ["payments", "summary"],
    queryFn: () => api<PaymentSummary>("/payments/summary"),
  });
}

export function useOutstanding() {
  return useQuery({
    queryKey: ["payments", "outstanding"],
    queryFn: () => api<OpenBill[]>("/payments/outstanding"),
  });
}

export function useReceived() {
  return useQuery({
    queryKey: ["payments", "received"],
    queryFn: () => api<ReceivedPayment[]>("/payments"),
  });
}

/** Payments change bill balances, so both bills and payments are refreshed. */
function usePaymentMutation<T, R>(mutationFn: (arg: T) => Promise<R>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["payments"] }),
        queryClient.invalidateQueries({ queryKey: ["bills"] }),
      ]);
    },
  });
}

export function useRecordPayment() {
  return usePaymentMutation(({ billId, ...body }: PaymentInput & { billId: number }) =>
    api(`/bills/${billId}/payments`, { method: "POST", body }),
  );
}

export function useDeletePayment() {
  return usePaymentMutation((id: number) => api<null>(`/payments/${id}`, { method: "DELETE" }));
}
