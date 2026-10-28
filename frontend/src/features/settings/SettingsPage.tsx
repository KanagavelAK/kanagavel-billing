import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { NavLink, Outlet } from "react-router";
import { z } from "zod";

import { PageHeader } from "../../components/AppLayout";
import { Alert, Button, Card, FullPageSpinner, TextField } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { NumberingCard } from "../bills/NumberingCard";
import { useChangePassword, useMe, useSetupStatus, useUpdateRecoveryEmail } from "../auth/api";
import { email, passwordPair, passwordsMatch, passwordsMatchError } from "../auth/schemas";
import { useBusiness, useUpdateBusiness } from "../business/api";
import { BusinessForm } from "../business/BusinessForm";

function BusinessSection() {
  const business = useBusiness();
  const update = useUpdateBusiness();
  if (business.isPending) return <FullPageSpinner />;
  if (business.isError) return <Alert tone="error">{errorMessage(business.error)}</Alert>;
  const { state_code: _, ...values } = business.data;
  return (
    <Card title="Business details" description="Printed at the top of every bill.">
      <BusinessForm
        defaultValues={values}
        submitLabel="Save business details"
        onSubmit={(v) => update.mutate(v)}
        pending={update.isPending}
        error={errorMessage(update.error)}
        success={update.isSuccess ? "Business details saved." : undefined}
      />
    </Card>
  );
}

const passwordSchema = z
  .object({ current_password: z.string().min(1, "Enter your current password"), ...passwordPair })
  .refine(passwordsMatch, passwordsMatchError);

function PasswordSection() {
  const change = useChangePassword();
  const { register, handleSubmit, formState, reset } = useForm({
    resolver: zodResolver(passwordSchema),
  });
  const { errors } = formState;
  return (
    <Card title="Change password" description="Other devices will be logged out.">
      <form
        onSubmit={handleSubmit((v) =>
          change.mutate(
            { current_password: v.current_password, new_password: v.password },
            { onSuccess: () => reset() },
          ),
        )}
        className="space-y-4"
        noValidate
      >
        {change.isError && <Alert tone="error">{errorMessage(change.error)}</Alert>}
        {change.isSuccess && <Alert tone="success">Password changed.</Alert>}
        <TextField
          label="Current password"
          type="password"
          autoComplete="current-password"
          {...register("current_password")}
          error={errors.current_password?.message}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="New password"
            type="password"
            autoComplete="new-password"
            hint="At least 8 characters"
            {...register("password")}
            error={errors.password?.message}
          />
          <TextField
            label="Type it again"
            type="password"
            autoComplete="new-password"
            {...register("confirm")}
            error={errors.confirm?.message}
          />
        </div>
        <Button type="submit" loading={change.isPending}>
          Change password
        </Button>
      </form>
    </Card>
  );
}

const recoverySchema = z.object({
  recovery_email: email,
  current_password: z.string().min(1, "Enter your current password"),
});

function RecoveryEmailSection() {
  const me = useMe();
  const update = useUpdateRecoveryEmail();
  const { register, handleSubmit, formState, resetField } = useForm({
    resolver: zodResolver(recoverySchema),
    values: { recovery_email: me.data?.recovery_email ?? "", current_password: "" },
  });
  const { errors } = formState;
  return (
    <Card title="Recovery email" description="Password reset links are sent to this address.">
      <form
        onSubmit={handleSubmit((v) =>
          update.mutate(v, { onSuccess: () => resetField("current_password") }),
        )}
        className="space-y-4"
        noValidate
      >
        {update.isError && <Alert tone="error">{errorMessage(update.error)}</Alert>}
        {update.isSuccess && <Alert tone="success">Recovery email saved.</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="Recovery email"
            type="email"
            {...register("recovery_email")}
            error={errors.recovery_email?.message}
          />
          <TextField
            label="Current password"
            type="password"
            autoComplete="current-password"
            {...register("current_password")}
            error={errors.current_password?.message}
          />
        </div>
        <Button type="submit" loading={update.isPending}>
          Save recovery email
        </Button>
      </form>
    </Card>
  );
}

function EmailStatusSection() {
  const status = useSetupStatus();
  const configured = status.data?.email_configured;
  return (
    <Card title="Sending email (Gmail)">
      {configured ? (
        <Alert tone="success">
          Gmail is connected. Password reset links (and later, signed bills) are sent from it.
        </Alert>
      ) : (
        <div className="space-y-3 text-[15px] text-slate-700">
          <Alert tone="info">Gmail is not connected yet, so emails can't be sent.</Alert>
          <ol className="list-decimal space-y-1 pl-5">
            <li>
              In the Google account, turn on 2-Step Verification and create an{" "}
              <strong>App Password</strong>.
            </li>
            <li>
              Open the <strong>.env</strong> file in the app folder and fill in{" "}
              <code className="rounded bg-slate-100 px-1">SMTP_USERNAME</code> (the Gmail address)
              and <code className="rounded bg-slate-100 px-1">SMTP_PASSWORD</code> (the app
              password).
            </li>
            <li>
              Double-click <strong>update.bat</strong> to restart the app with the new settings.
            </li>
          </ol>
        </div>
      )}
    </Card>
  );
}

const TABS = [
  { to: "/settings", label: "Business" },
  { to: "/settings/account", label: "Login & password" },
  { to: "/settings/materials", label: "Materials" },
  { to: "/settings/email", label: "Email" },
];

/** Settings page with tabs; each tab is its own route (see App.tsx). */
export function SettingsLayout() {
  return (
    <>
      <PageHeader title="Settings" />
      <nav className="mb-6 flex gap-1 overflow-x-auto border-b border-slate-200" aria-label="Settings">
        {TABS.map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            end
            className={({ isActive }) =>
              `-mb-px shrink-0 border-b-2 px-3 py-2.5 text-[15px] font-medium ${
                isActive
                  ? "border-brand-700 text-brand-800"
                  : "border-transparent text-slate-600 hover:text-slate-900"
              }`
            }
          >
            {tab.label}
          </NavLink>
        ))}
      </nav>
      <Outlet />
    </>
  );
}

export function BusinessSettings() {
  return (
    <div className="space-y-6">
      <BusinessSection />
      <NumberingCard />
    </div>
  );
}

export function AccountSettings() {
  return (
    <div className="space-y-6">
      <PasswordSection />
      <RecoveryEmailSection />
    </div>
  );
}

export function EmailSettings() {
  return <EmailStatusSection />;
}
