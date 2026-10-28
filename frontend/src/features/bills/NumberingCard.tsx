import { useState, type FormEvent } from "react";

import { Alert, Button, Card, TextField } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { useNumbering, useSetNumbering } from "./api";
import { fyLabel } from "./calc";

/** Where this year's bill numbers continue from (e.g. after bills made in Excel). */
export function NumberingCard() {
  const numbering = useNumbering(undefined);
  const save = useSetNumbering();
  const [value, setValue] = useState<string>();

  if (!numbering.data) return null;
  const { fy, next_number, last_used } = numbering.data;
  const shown = value ?? String(next_number);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate({ fy, next_number: Number(shown) }, { onSuccess: () => setValue(undefined) });
  };

  return (
    <Card
      title="Bill numbers"
      description={`Numbers start again from 001 every April. This year: ${fyLabel(fy)}.`}
    >
      <form onSubmit={submit} className="space-y-4" noValidate>
        {save.isError && <Alert tone="error">{errorMessage(save.error)}</Alert>}
        {save.isSuccess && (
          <Alert tone="success">
            The next bill will be number {String(save.data.next_number).padStart(3, "0")}.
          </Alert>
        )}
        <p className="text-[15px] text-slate-700">
          {last_used === null
            ? "No bills made in the app this year yet."
            : `Last bill made in the app this year: ${String(last_used).padStart(3, "0")}.`}{" "}
          If you already made bills this year in Excel (for example up to 014), set the next number
          to 015.
        </p>
        <div className="flex flex-wrap items-end gap-3">
          <TextField
            label="Next bill number"
            inputMode="numeric"
            className="w-40"
            value={shown}
            onChange={(e) => setValue(e.target.value.replace(/\D/g, ""))}
          />
          <Button type="submit" loading={save.isPending} disabled={!shown || Number(shown) < 1}>
            Save
          </Button>
        </div>
      </form>
    </Card>
  );
}
