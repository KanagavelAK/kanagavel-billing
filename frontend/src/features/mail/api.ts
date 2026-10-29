import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../lib/api";
import { setupStatusKey } from "../auth/api";

export type EmailSettings = {
  configured: boolean;
  source: "app" | "env" | null;
  gmail_address: string;
  from_name: string;
  has_password: boolean;
};

const emailSettingsKey = ["email-settings"];

export function useEmailSettings() {
  return useQuery({ queryKey: emailSettingsKey, queryFn: () => api<EmailSettings>("/email-settings") });
}

function useEmailSettingsMutation<T, R>(mutationFn: (arg: T) => Promise<R>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: emailSettingsKey }),
        queryClient.invalidateQueries({ queryKey: setupStatusKey }),
      ]);
    },
  });
}

export function useSaveEmailSettings() {
  return useEmailSettingsMutation(
    (body: { gmail_address: string; app_password: string; from_name: string }) =>
      api<EmailSettings>("/email-settings", { method: "PUT", body }),
  );
}

export function useRemoveEmailSettings() {
  return useEmailSettingsMutation(() => api<null>("/email-settings", { method: "DELETE" }));
}

export function useSendTestEmail() {
  return useMutation({
    mutationFn: () => api<{ message: string }>("/email-settings/test", { method: "POST" }),
  });
}

export type SentEmail = {
  id: number;
  sent_at: string;
  bill_id: number;
  bill_number: string;
  fy: number;
  company_name: string;
  to: string;
  cc: string;
  attachments: string;
};

/** Under "bills" so sending a bill email refreshes it. */
export function useSentEmails() {
  return useQuery({
    queryKey: ["bills", "sent-emails"],
    queryFn: () => api<SentEmail[]>("/sent-emails?limit=100"),
  });
}

export type EmailDraft ={ to: string; cc: string; subject: string; body: string };

export function useEmailDraft(billId: number, enabled: boolean) {
  return useQuery({
    queryKey: ["bills", "email-draft", billId],
    queryFn: () => api<EmailDraft>(`/bills/${billId}/email-draft`),
    enabled,
    staleTime: Infinity,
  });
}
