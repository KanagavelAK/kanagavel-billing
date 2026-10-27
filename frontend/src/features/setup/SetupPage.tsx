import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router";
import { z } from "zod";

import { AuthLayout } from "../../components/AuthLayout";
import { Button, TextField } from "../../components/ui";
import { api, errorMessage } from "../../lib/api";
import { meKey, setupStatusKey, type Me } from "../auth/api";
import {
  email,
  passwordPair,
  passwordsMatch,
  passwordsMatchError,
  username,
} from "../auth/schemas";
import { BusinessForm, type BusinessProfile } from "../business/BusinessForm";

const accountSchema = z
  .object({ username, ...passwordPair, recovery_email: email })
  .refine(passwordsMatch, passwordsMatchError);
type Account = z.infer<typeof accountSchema>;

function Steps({ step }: { step: 1 | 2 }) {
  const items = ["Login details", "Business details"];
  return (
    <ol className="mb-6 flex items-center gap-3 text-sm">
      {items.map((label, i) => {
        const n = i + 1;
        const done = n < step;
        const active = n === step;
        return (
          <li key={label} className="flex items-center gap-2">
            <span
              className={`flex size-6 items-center justify-center rounded-full text-xs font-semibold ${
                done || active ? "bg-brand-700 text-white" : "bg-slate-200 text-slate-600"
              }`}
            >
              {done ? <Check className="size-3.5" /> : n}
            </span>
            <span className={active ? "font-semibold text-slate-900" : "text-slate-500"}>
              {label}
            </span>
            {n < items.length && <span className="mx-1 h-px w-8 bg-slate-300" aria-hidden />}
          </li>
        );
      })}
    </ol>
  );
}

export function SetupPage() {
  const [step, setStep] = useState<1 | 2>(1);
  const [account, setAccount] = useState<Account | null>(null);
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const accountForm = useForm<Account>({
    resolver: zodResolver(accountSchema),
    defaultValues: account ?? undefined,
  });

  const setup = useMutation({
    mutationFn: (business: BusinessProfile) =>
      api<Me>("/setup", {
        method: "POST",
        body: {
          username: account!.username,
          password: account!.password,
          recovery_email: account!.recovery_email,
          business,
        },
      }),
    onSuccess: async (me) => {
      queryClient.setQueryData(meKey, me);
      await queryClient.invalidateQueries({ queryKey: setupStatusKey });
      navigate("/", { replace: true });
    },
  });

  const { errors } = accountForm.formState;

  return (
    <AuthLayout
      wide
      title="Welcome! Let's set up the app"
      subtitle="This is done only once. You can change everything later in Settings."
    >
      <Steps step={step} />
      {step === 1 ? (
        <form
          onSubmit={accountForm.handleSubmit((values) => {
            setAccount(values);
            setStep(2);
          })}
          className="space-y-4"
          noValidate
        >
          <TextField
            label="Username"
            autoFocus
            autoComplete="username"
            hint="Used to log in, e.g. kanagavel"
            {...accountForm.register("username")}
            error={errors.username?.message}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField
              label="Password"
              type="password"
              autoComplete="new-password"
              hint="At least 8 characters"
              {...accountForm.register("password")}
              error={errors.password?.message}
            />
            <TextField
              label="Type it again"
              type="password"
              autoComplete="new-password"
              {...accountForm.register("confirm")}
              error={errors.confirm?.message}
            />
          </div>
          <TextField
            label="Recovery email"
            type="email"
            autoComplete="email"
            hint="If you forget the password, a reset link is sent here."
            {...accountForm.register("recovery_email")}
            error={errors.recovery_email?.message}
          />
          <div className="flex justify-end">
            <Button type="submit">Next: business details</Button>
          </div>
        </form>
      ) : (
        <BusinessForm
          submitLabel="Finish setup"
          onSubmit={(business) => setup.mutate(business)}
          pending={setup.isPending}
          error={errorMessage(setup.error)}
          secondaryAction={
            <Button type="button" variant="secondary" onClick={() => setStep(1)}>
              <ArrowLeft className="size-4" /> Back
            </Button>
          }
        />
      )}
    </AuthLayout>
  );
}
