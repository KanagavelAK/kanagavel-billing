import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "../../lib/api";

/** Companies (customers we bill) and suppliers share the same details and API. */
export type PartyKind = "companies" | "suppliers";

export type PartyInput = {
  name: string;
  address1: string;
  address2: string;
  address3: string;
  state_code: string;
  gstin: string;
  contact_name: string;
  email: string;
  phone: string;
  notes: string;
};

export type Party = PartyInput & { id: number; state_name: string };

export type IndianState = { code: string; name: string };

export function useParties(kind: PartyKind, options: { refetchOnWindowFocus?: boolean } = {}) {
  return useQuery({ queryKey: [kind], queryFn: () => api<Party[]>(`/${kind}`), ...options });
}

export function useParty(kind: PartyKind, id: number | undefined) {
  return useQuery({
    queryKey: [kind, id],
    queryFn: () => api<Party>(`/${kind}/${id}`),
    enabled: id !== undefined,
  });
}

export function useSaveParty(kind: PartyKind, id: number | undefined) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: PartyInput) =>
      id === undefined
        ? api<Party>(`/${kind}`, { method: "POST", body })
        : api<Party>(`/${kind}/${id}`, { method: "PUT", body }),
    onSuccess: async (party) => {
      queryClient.setQueryData([kind, party.id], party);
      await queryClient.invalidateQueries({ queryKey: [kind], exact: true });
    },
  });
}

export function useDeleteParty(kind: PartyKind) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api<null>(`/${kind}/${id}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [kind], exact: true }),
  });
}

export function useStates() {
  return useQuery({
    queryKey: ["states"],
    queryFn: () => api<IndianState[]>("/states"),
    staleTime: Infinity,
  });
}
