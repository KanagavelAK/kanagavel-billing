import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router";
import { z } from "zod";

import { AuthLayout } from "../../components/AuthLayout";
import { Alert, Button, TextField } from "../../components/ui";
import { ApiError, errorMessage } from "../../lib/api";
import { useResetPassword } from "./api";
import { passwordPair, passwordsMatch, passwordsMatchError } from "./schemas";

const schema = z.object(passwordPair).refine(passwordsMatch, passwordsMatchError);
type Values = z.infer<typeof schema>;

export function ResetPasswordPage() {
  // Read the token once, then remove it from the address bar and browser history.
  const [token] = useState(() => new URLSearchParams(window.location.search).get("token") ?? "");
  useEffect(() => {
    window.history.replaceState(null, "", "/reset-password");
  }, []);

  const reset = useResetPassword();
  const navigate = useNavigate();
  const { register, handleSubmit, formState } = useForm<Values>({
    resolver: zodResolver(schema),
  });

  if (!token) {
    return (
      <AuthLayout title="Reset password">
        <div className="space-y-4">
          <Alert tone="error">This reset link is incomplete. Ask for a new one.</Alert>
          <Link to="/forgot-password" className="text-sm font-medium text-brand-700 hover:underline">
            Get a new reset link
          </Link>
        </div>
      </AuthLayout>
    );
  }

  const onSubmit = handleSubmit((values) =>
    reset.mutate(
      { token, new_password: values.password },
      { onSuccess: () => navigate("/login", { replace: true, state: { reset: true } }) },
    ),
  );

  return (
    <AuthLayout title="Choose a new password" subtitle="This logs you out on every device.">
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {reset.isError && (
          <Alert tone="error">
            {errorMessage(reset.error)}{" "}
            {reset.error instanceof ApiError && reset.error.status === 400 && (
              <Link to="/forgot-password" className="font-medium underline">
                Get a new link
              </Link>
            )}
          </Alert>
        )}
        <TextField
          label="New password"
          type="password"
          autoComplete="new-password"
          autoFocus
          hint="At least 8 characters"
          {...register("password")}
          error={formState.errors.password?.message}
        />
        <TextField
          label="Type it again"
          type="password"
          autoComplete="new-password"
          {...register("confirm")}
          error={formState.errors.confirm?.message}
        />
        <Button type="submit" className="w-full" loading={reset.isPending}>
          Save new password
        </Button>
      </form>
    </AuthLayout>
  );
}
