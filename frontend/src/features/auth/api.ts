import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError } from "../../lib/api";

export type SetupStatus = { setup_required: boolean; email_configured: boolean; business_name: string };
export type Me = { username: string; recovery_email: string };
type Message = { message: string };

export const setupStatusKey = ["setup-status"];
export const meKey = ["me"];

export function useSetupStatus() {
  return useQuery({
    queryKey: setupStatusKey,
    queryFn: () => api<SetupStatus>("/setup/status"),
  });
}

export function useMe() {
  return useQuery({
    queryKey: meKey,
    queryFn: async () => {
      try {
        return await api<Me>("/auth/me");
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },
  });
}

export function useLogin() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: { username: string; password: string }) =>
      api<Me>("/auth/login", { method: "POST", body }),
    onSuccess: (me) => queryClient.setQueryData(meKey, me),
  });
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api<Message>("/auth/logout", { method: "POST" }),
    onSettled: () => {
      queryClient.clear();
      queryClient.setQueryData(meKey, null);
    },
  });
}

export function useForgotPassword() {
  return useMutation({
    mutationFn: (identifier: string) =>
      api<Message>("/auth/forgot-password", { method: "POST", body: { identifier } }),
  });
}

export function useResetPassword() {
  return useMutation({
    mutationFn: (body: { token: string; new_password: string }) =>
      api<Message>("/auth/reset-password", { method: "POST", body }),
  });
}

export function useChangePassword() {
  return useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) =>
      api<Message>("/auth/change-password", { method: "POST", body }),
  });
}

export function useUpdateRecoveryEmail() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: { recovery_email: string; current_password: string }) =>
      api<Me>("/auth/recovery-email", { method: "PUT", body }),
    onSuccess: (me) => queryClient.setQueryData(meKey, me),
  });
}
