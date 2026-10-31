import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, apiUpload } from "../../lib/api";

export type Backup = {
  name: string;
  size: number;
  created_at: string;
  label: string;
  kind: string;
  business_name: string;
  bills: number;
  purchases: number;
  files: number;
};

export type BackupList = { folder: string; keep: number; automatic: boolean; backups: Backup[] };

export const backupUrl = (name: string) => `/api/backups/${encodeURIComponent(name)}`;

export function useBackups() {
  return useQuery({ queryKey: ["backups"], queryFn: () => api<BackupList>("/backups"), staleTime: 0 });
}

function useBackupMutation<T, R>(mutationFn: (arg: T) => Promise<R>) {
  const queryClient = useQueryClient();
  return useMutation({ mutationFn, onSuccess: () => queryClient.invalidateQueries({ queryKey: ["backups"] }) });
}

export function useBackUpNow() {
  return useBackupMutation(() => api<Backup>("/backups", { method: "POST" }));
}

export function useUploadBackup() {
  return useBackupMutation((file: File) => apiUpload<Backup>("/backups/upload", file));
}

/** After a restore everything in the browser is out of date, and the login has ended. */
export function useRestoreBackup() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ name, password }: { name: string; password: string }) =>
      api<{ message: string; safety_backup: string }>(`/backups/${encodeURIComponent(name)}/restore`, {
        method: "POST",
        body: { password },
      }),
    onSuccess: () => queryClient.clear(),
  });
}
