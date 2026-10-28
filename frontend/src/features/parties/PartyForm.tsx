import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect, type ReactNode } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { Alert, Button, SelectField, TextAreaField, TextField } from "../../components/ui";
import { gstinProblem, normalizeGstin } from "../../lib/gstin";
import type { IndianState, PartyInput } from "./api";
import type { PartyKindText } from "./kinds";

const EMPTY: PartyInput = {
  name: "",
  address1: "",
  address2: "",
  address3: "",
  state_code: "",
  gstin: "",
  contact_name: "",
  email: "",
  phone: "",
  notes: "",
};

function makeSchema(states: IndianState[]) {
  const nameOf = (code: string) => states.find((s) => s.code === code)?.name ?? code;
  return z
    .object({
      name: z.string().trim().min(1, "Enter the name").max(120, "Too long"),
      address1: z.string().trim().min(1, "Enter the first address line").max(80, "Too long"),
      address2: z.string().trim().max(80, "Too long"),
      address3: z.string().trim().max(80, "Too long"),
      state_code: z.string().min(1, "Choose the state"),
      gstin: z.string(),
      contact_name: z.string().trim().max(100, "Too long"),
      email: z
        .string()
        .trim()
        .refine((v) => v === "" || z.email().safeParse(v).success, "Enter a valid email address"),
      phone: z.string().trim().max(100, "Too long"),
      notes: z.string().max(1000, "Too long"),
    })
    .superRefine((values, ctx) => {
      if (!values.gstin.trim()) return;
      const problem = gstinProblem(values.gstin);
      const gstinState = normalizeGstin(values.gstin).slice(0, 2);
      if (problem) {
        ctx.addIssue({ code: "custom", path: ["gstin"], message: problem });
      } else if (values.state_code && gstinState !== values.state_code) {
        ctx.addIssue({
          code: "custom",
          path: ["gstin"],
          message: `This GSTIN is from ${nameOf(gstinState)}, but the state chosen is ${nameOf(values.state_code)}`,
        });
      }
    });
}

export function PartyForm({
  text,
  states,
  defaultValues = EMPTY,
  onSubmit,
  pending,
  error,
  actions,
}: {
  text: PartyKindText;
  states: IndianState[];
  defaultValues?: PartyInput;
  onSubmit: (values: PartyInput) => void;
  pending: boolean;
  error?: string;
  actions?: ReactNode;
}) {
  const { register, handleSubmit, formState, control, setValue, getValues } = useForm<PartyInput>({
    resolver: zodResolver(makeSchema(states)),
    defaultValues,
  });
  const values = useWatch({ control });
  const { errors } = formState;

  // Typing a GSTIN picks the state automatically (its first 2 digits are the state code).
  const gstinState = normalizeGstin(values.gstin ?? "").slice(0, 2);
  useEffect(() => {
    if (states.some((s) => s.code === gstinState) && getValues("state_code") !== gstinState) {
      setValue("state_code", gstinState, { shouldValidate: formState.isSubmitted });
    }
  }, [gstinState, states, getValues, setValue, formState.isSubmitted]);

  const stateName = states.find((s) => s.code === values.state_code)?.name ?? "";

  return (
    <form
      onSubmit={handleSubmit((v) => onSubmit({ ...v, gstin: normalizeGstin(v.gstin) }))}
      className="space-y-6"
      noValidate
    >
      {error && <Alert tone="error">{error}</Alert>}

      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          className="sm:col-span-2"
          label="Name (as printed on the bill)"
          placeholder="M/S.ABC TRADERS"
          {...register("name")}
          error={errors.name?.message}
        />
        <TextField
          className="sm:col-span-2"
          label="Address line 1"
          placeholder="Plot no: 12,"
          {...register("address1")}
          error={errors.address1?.message}
        />
        <TextField
          label="Address line 2"
          placeholder="Industrial estate,"
          {...register("address2")}
          error={errors.address2?.message}
        />
        <TextField
          label="Address line 3"
          placeholder="City-PIN, e.g. Chennai-600032"
          {...register("address3")}
          error={errors.address3?.message}
        />
        <TextField
          label="GSTIN"
          hint="Optional. The state is filled in from it."
          autoCapitalize="characters"
          spellCheck={false}
          {...register("gstin")}
          error={errors.gstin?.message}
        />
        <SelectField label="State" {...register("state_code")} error={errors.state_code?.message}>
          <option value="">Choose…</option>
          {states.map((s) => (
            <option key={s.code} value={s.code}>
              {s.name} ({s.code})
            </option>
          ))}
        </SelectField>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label={text.contactLabel} {...register("contact_name")} error={errors.contact_name?.message} />
        <TextField label="Phone" {...register("phone")} error={errors.phone?.message} />
        <TextField
          className="sm:col-span-2"
          label={text.emailLabel}
          type="email"
          hint={text.emailHint}
          {...register("email")}
          error={errors.email?.message}
        />
        <TextAreaField
          className="sm:col-span-2"
          label="Notes"
          rows={2}
          {...register("notes")}
          error={errors.notes?.message}
        />
      </div>

      <div>
        <p className="mb-2 text-sm font-medium text-slate-700">How it appears on the bill</p>
        <div className="max-w-sm rounded-lg border border-slate-300 bg-slate-50 px-4 py-3 text-sm leading-6 text-slate-800">
          <p className="font-bold">Details of Receiver (Billed to)</p>
          <p className="text-base font-bold">{values.name || "Name"}</p>
          {values.address1 && <p>{values.address1}</p>}
          {values.address2 && <p>{values.address2}</p>}
          {values.address3 && <p>{values.address3}</p>}
          <p>{stateName || "State"}</p>
          <p>GST No:{normalizeGstin(values.gstin ?? "")}</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" loading={pending}>
          Save
        </Button>
        {actions}
      </div>
    </form>
  );
}
