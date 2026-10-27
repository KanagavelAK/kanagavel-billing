import { zodResolver } from "@hookform/resolvers/zod";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { Alert, Button, TextField } from "../../components/ui";
import { gstinProblem, normalizeGstin } from "../../lib/gstin";

export type BusinessProfile = {
  name: string;
  address: string;
  email: string;
  phone: string;
  gstin: string;
};

const schema = z.object({
  name: z.string().trim().min(1, "Enter the business name").max(200),
  address: z.string().trim().min(1, "Enter the address").max(300),
  email: z.string().trim().max(200),
  phone: z.string().trim().max(100),
  gstin: z.string().superRefine((value, ctx) => {
    const problem = gstinProblem(value);
    if (problem) ctx.addIssue({ code: "custom", message: problem });
  }),
});

const EMPTY: BusinessProfile = { name: "", address: "", email: "", phone: "", gstin: "" };

/** Business details form with a live preview of the bill header. */
export function BusinessForm({
  defaultValues = EMPTY,
  submitLabel,
  onSubmit,
  pending,
  error,
  success,
  secondaryAction,
}: {
  defaultValues?: BusinessProfile;
  submitLabel: string;
  onSubmit: (values: BusinessProfile) => void;
  pending: boolean;
  error?: string;
  success?: string;
  secondaryAction?: React.ReactNode;
}) {
  const { register, handleSubmit, formState, control } = useForm<BusinessProfile>({
    resolver: zodResolver(schema),
    defaultValues,
  });
  const values = useWatch({ control });
  const { errors } = formState;

  return (
    <form
      onSubmit={handleSubmit((v) => onSubmit({ ...v, gstin: normalizeGstin(v.gstin) }))}
      className="space-y-5"
      noValidate
    >
      {error && <Alert tone="error">{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}

      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          className="sm:col-span-2"
          label="Business name"
          placeholder="Kanagavel Enterprises"
          {...register("name")}
          error={errors.name?.message}
        />
        <TextField
          className="sm:col-span-2"
          label="Address"
          hint="One line, as printed under the name on the bill"
          {...register("address")}
          error={errors.address?.message}
        />
        <TextField
          label="Website / email line"
          {...register("email")}
          error={errors.email?.message}
        />
        <TextField
          label="Phone number(s)"
          hint="e.g. 9000000001, 9000000002"
          {...register("phone")}
          error={errors.phone?.message}
        />
        <TextField
          className="sm:col-span-2"
          label="Our GSTIN"
          hint="15 characters. Checked for typing mistakes."
          autoCapitalize="characters"
          spellCheck={false}
          {...register("gstin")}
          error={errors.gstin?.message}
        />
      </div>

      <div>
        <p className="mb-2 text-sm font-medium text-slate-700">How it appears on the bill</p>
        <div className="rounded-lg border border-slate-300 bg-slate-50 px-4 py-4 text-center">
          <p className="text-xl font-bold text-slate-900">{values.name || "Business name"}</p>
          <p className="text-sm font-semibold text-slate-800">{values.address || "Address"}</p>
          {values.email && <p className="text-sm text-slate-700 underline">{values.email}</p>}
          <p className="text-sm text-slate-700 underline">Phone No:{values.phone}</p>
          <p className="mt-2 text-left text-sm font-bold text-slate-900">
            GSTIN:{normalizeGstin(values.gstin ?? "")}
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        {secondaryAction}
        <Button type="submit" loading={pending}>
          {submitLabel}
        </Button>
      </div>
    </form>
  );
}
