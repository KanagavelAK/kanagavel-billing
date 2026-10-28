import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, apiUpload } from "../../lib/api";

export type MaterialInput = { name: string; hsn_sac: string; unit: string };
export type Material = MaterialInput & { id: number };
export type ImportResult = { added: number; already_there: number };

const materialsKey = ["materials"];

export function useMaterials() {
  return useQuery({ queryKey: materialsKey, queryFn: () => api<Material[]>("/materials") });
}

function useMaterialMutation<T, R>(mutationFn: (arg: T) => Promise<R>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: materialsKey }),
  });
}

export function useAddMaterial() {
  return useMaterialMutation((body: MaterialInput) =>
    api<Material>("/materials", { method: "POST", body }),
  );
}

export function useUpdateMaterial() {
  return useMaterialMutation(({ id, ...body }: Material) =>
    api<Material>(`/materials/${id}`, { method: "PUT", body }),
  );
}

export function useDeleteMaterial() {
  return useMaterialMutation((id: number) => api<null>(`/materials/${id}`, { method: "DELETE" }));
}

export function useImportText() {
  return useMaterialMutation((text: string) =>
    api<ImportResult>("/materials/import-text", { method: "POST", body: { text } }),
  );
}

export function useImportFile() {
  return useMaterialMutation((file: File) => apiUpload<ImportResult>("/materials/import-file", file));
}
