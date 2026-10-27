import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../lib/api";
import type { BusinessProfile } from "./BusinessForm";

export type BusinessProfileOut = BusinessProfile & { state_code: string };

const businessKey = ["business"];

export function useBusiness() {
  return useQuery({ queryKey: businessKey, queryFn: () => api<BusinessProfileOut>("/business") });
}

export function useUpdateBusiness() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: BusinessProfile) =>
      api<BusinessProfileOut>("/business", { method: "PUT", body }),
    onSuccess: (profile) => queryClient.setQueryData(businessKey, profile),
  });
}
