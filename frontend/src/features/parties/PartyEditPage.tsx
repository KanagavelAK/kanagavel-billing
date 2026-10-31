import { ArrowLeft, ChartColumn, Trash2 } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Alert, buttonClasses, Card, ConfirmButton, FullPageSpinner } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import {
  useDeleteParty,
  useParty,
  useSaveParty,
  useStates,
  type Party,
  type PartyInput,
  type PartyKind,
} from "./api";
import { PARTY_KINDS } from "./kinds";
import { PartyForm } from "./PartyForm";

function toInput({ id: _id, state_name: _stateName, ...input }: Party): PartyInput {
  return input;
}

/** Add (``/companies/new``) or edit (``/companies/:id``) a company or supplier. */
export function PartyEditPage({ kind }: { kind: PartyKind }) {
  const text = PARTY_KINDS[kind];
  const { id: idParam } = useParams();
  const id = idParam && idParam !== "new" ? Number(idParam) : undefined;
  const navigate = useNavigate();

  const states = useStates();
  const party = useParty(kind, id);
  const save = useSaveParty(kind, id);
  const remove = useDeleteParty(kind);

  const backToList = (message: string) => navigate(text.path, { state: { message } });
  const back = (
    <Link to={text.path} className={buttonClasses("secondary")}>
      Cancel
    </Link>
  );

  if (states.isPending || (id !== undefined && party.isPending)) return <FullPageSpinner />;
  const loadError = states.error ?? party.error;
  if (loadError) return <Alert tone="error">{errorMessage(loadError)}</Alert>;

  return (
    <div className="mx-auto max-w-4xl">
      <Link
        to={text.path}
        className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:underline"
      >
        <ArrowLeft className="size-4" /> {text.title}
      </Link>
      <PageHeader
        title={party.data ? party.data.name : text.addLabel}
        action={
          party.data && (
            <Link
              to={`/reports/${kind === "companies" ? "customers" : "suppliers"}/${party.data.id}`}
              className={buttonClasses("secondary")}
            >
              <ChartColumn className="size-4" aria-hidden /> Bills &amp; history
            </Link>
          )
        }
      />

      <Card>
        <PartyForm
          key={party.data?.id ?? "new"}
          text={text}
          states={states.data ?? []}
          defaultValues={party.data ? toInput(party.data) : undefined}
          pending={save.isPending}
          error={errorMessage(save.error)}
          onSubmit={(v) => save.mutate(v, { onSuccess: (p) => backToList(`Saved “${p.name}”.`) })}
          actions={back}
        />
      </Card>

      {party.data && (
        <Card className="mt-6" title={`Delete this ${text.singular}`}>
          {remove.isError && (
            <div className="mb-3">
              <Alert tone="error">{errorMessage(remove.error)}</Alert>
            </div>
          )}
          <ConfirmButton
            label={
              <>
                <Trash2 className="size-4" aria-hidden /> Delete {text.singular}
              </>
            }
            question={`Delete “${party.data.name}”?`}
            confirmLabel="Yes, delete"
            pending={remove.isPending}
            onConfirm={() =>
              remove.mutate(party.data!.id, {
                onSuccess: () => backToList(`Deleted “${party.data!.name}”.`),
              })
            }
          />
        </Card>
      )}
    </div>
  );
}
