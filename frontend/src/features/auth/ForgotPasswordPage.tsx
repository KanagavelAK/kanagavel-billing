import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowLeft } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link } from "react-router";
import { z } from "zod";

import { AuthLayout } from "../../components/AuthLayout";
import { Alert, Button, FullPageSpinner, TextField } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { useForgotPassword, useSetupStatus } from "./api";

const schema = z.object({
  identifier: z.string().trim().min(1, "Enter your username or recovery email"),
});
type Values = z.infer<typeof schema>;

export function ForgotPasswordPage() {
  const status = useSetupStatus();
  const forgot = useForgotPassword();
  const { register, handleSubmit, formState } = useForm<Values>({
    resolver: zodResolver(schema),
  });

  if (status.isPending) return <FullPageSpinner />;

  const backToLogin = (
    <Link
      to="/login"
      className="inline-flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:underline"
    >
      <ArrowLeft className="size-4" /> Back to log in
    </Link>
  );

  if (status.data && !status.data.email_configured) {
    return (
      <AuthLayout title="Forgot password">
        <div className="space-y-4">
          <Alert tone="info">
            Email isn't set up yet, so a reset link can't be sent. On the office computer, open
            the app folder and double-click <strong>reset-password.bat</strong> to choose a new
            password.
          </Alert>
          {backToLogin}
        </div>
      </AuthLayout>
    );
  }

  if (forgot.isSuccess) {
    return (
      <AuthLayout title="Check your email">
        <div className="space-y-4">
          <Alert tone="success">{forgot.data.message}</Alert>
          <p className="text-[15px] text-slate-600">
            Open the link in that email within 30 minutes. If it doesn't arrive in a few minutes,
            check the spam folder.
          </p>
          {backToLogin}
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="Forgot password"
      subtitle="Enter your username or recovery email. We'll email you a link to set a new password."
    >
      <form
        onSubmit={handleSubmit((v) => forgot.mutate(v.identifier))}
        className="space-y-4"
        noValidate
      >
        {forgot.isError && <Alert tone="error">{errorMessage(forgot.error)}</Alert>}
        <TextField
          label="Username or recovery email"
          autoFocus
          autoComplete="username"
          {...register("identifier")}
          error={formState.errors.identifier?.message}
        />
        <Button type="submit" className="w-full" loading={forgot.isPending}>
          Send reset link
        </Button>
        <div className="text-center">{backToLogin}</div>
      </form>
    </AuthLayout>
  );
}
