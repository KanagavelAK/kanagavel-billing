import { useMutation, useQueryClient } from "@tanstack/react-query";

import { apiForm } from "../../lib/api";

export type ImportStatus = "ready" | "check" | "exists" | "error";

export type PreviewRow = {
  file_name: string;
  status: ImportStatus;
  message: string;
  warnings: string[];
  fy: number | null;
  number_text: string;
  bill_date: string | null;
  company_name: string;
  company_gstin: string;
  company_is_new: boolean;
  items: number;
  tax_type: string;
  gst_rate: string | null;
  total: string | null;
  file_total: string | null;
};

export type ImportResult = {
  imported: number;
  marked_paid: number;
  companies_created: string[];
  skipped: string[];
};

function filesForm(files: File[]) {
  const form = new FormData();
  for (const file of files) form.append("files", file, file.name);
  return form;
}

export function usePreviewImport() {
  return useMutation({
    mutationFn: (files: File[]) => apiForm<PreviewRow[]>("/import/preview", filesForm(files)),
  });
}

export function useCommitImport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ files, choices }: { files: File[]; choices: { file_name: string; paid: boolean }[] }) => {
      const form = filesForm(files);
      form.append("choices", JSON.stringify(choices));
      return apiForm<ImportResult>("/import/commit", form);
    },
    // Bills, companies, payments and the dashboard all change.
    onSuccess: () => queryClient.invalidateQueries(),
  });
}
