import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Link, Navigate, useLocation, useNavigate } from "react-router";
import { z } from "zod";

import { AuthLayout } from "../../components/AuthLayout";
import { Alert, Button, TextField } from "../../components/ui";
import { requestWelcome } from "../../components/Welcome";
import { errorMessage } from "../../lib/api";
import { useLogin, useMe } from "./api";

const schema = z.object({
  username: z.string().trim().min(1, "Enter your username"),
  password: z.string().min(1, "Enter your password"),
});
type Values = z.infer<typeof schema>;

export function LoginPage() {
  const me = useMe();
  const login = useLogin();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/";
  const passwordWasReset = (location.state as { reset?: boolean } | null)?.reset;
  const notice = (location.state as { notice?: string } | null)?.notice; // e.g. after a restore

  const { register, handleSubmit, formState } = useForm<Values>({
    resolver: zodResolver(schema),
  });

  if (me.data) return <Navigate to={from} replace />;

  const onSubmit = handleSubmit((values) =>
    login.mutate(values, {
      onSuccess: () => {
        requestWelcome();
        navigate(from, { replace: true });
      },
    }),
  );

  return (
    <AuthLayout title="Log in" subtitle="Welcome back. Enter your username and password.">
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {passwordWasReset && (
          <Alert tone="success">Password changed. Log in with your new password.</Alert>
        )}
        {notice && <Alert tone="success">{notice}</Alert>}
        {login.isError && <Alert tone="error">{errorMessage(login.error)}</Alert>}
        <TextField
          label="Username"
          autoComplete="username"
          autoFocus
          {...register("username")}
          error={formState.errors.username?.message}
        />
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          {...register("password")}
          error={formState.errors.password?.message}
        />
        <Button type="submit" className="w-full" loading={login.isPending}>
          Log in
        </Button>
        <p className="text-center text-sm">
          <Link to="/forgot-password" className="font-medium text-brand-700 hover:underline">
            Forgot password?
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
