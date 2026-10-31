import { ArrowLeft } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router";

import { PageHeader } from "../../components/AppLayout";
import { Alert, buttonClasses, FullPageSpinner } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { useBusiness } from "../business/api";
import { useMaterials } from "../materials/api";
import { useParties } from "../parties/api";
import { useBill, useSaveBill } from "./api";
import { BillEditor } from "./BillSheet";

/** New bill (``/bills/new``) or edit (``/bills/:id/edit``). */
export function BillEditPage() {
  const { id: idParam } = useParams();
  const id = idParam ? Number(idParam) : undefined;
  const navigate = useNavigate();

  const business = useBusiness();
  // Picks up companies added in another tab ("New company") when coming back here.
  const companies = useParties("companies", { refetchOnWindowFocus: true });
  const materials = useMaterials();
  const bill = useBill(id);
  const save = useSaveBill(id);

  const loading = [business, companies, materials].some((q) => q.isPending) || (id !== undefined && bill.isPending);
  if (loading) return <FullPageSpinner />;
  const loadError = business.error ?? companies.error ?? materials.error ?? bill.error;
  if (loadError) return <Alert tone="error">{errorMessage(loadError)}</Alert>;
  if (bill.data?.status === "cancelled") {
    return <Alert tone="error">This bill is cancelled. Restore it before editing.</Alert>;
  }

  const back = id === undefined ? "/bills" : `/bills/${id}`;

  return (
    <div className="mx-auto max-w-5xl">
      <Link
        to={back}
        className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:underline"
      >
        <ArrowLeft className="size-4" /> {id === undefined ? "Sales bills" : `Bill ${bill.data?.number_text}`}
      </Link>
      <PageHeader
        title={id === undefined ? "New bill" : `Edit bill ${bill.data?.number_text}`}
        description={
          id === undefined
            ? "Saving creates the Excel file in the year and company folder."
            : "Saving rewrites the bill's Excel file."
        }
      />
      {companies.data!.length === 0 ? (
        <Alert tone="info">
          Add a company first.{" "}
          <Link to="/companies/new" className="font-medium underline">
            Add company
          </Link>
        </Alert>
      ) : (
        <BillEditor
          business={business.data!}
          companies={companies.data!}
          materials={materials.data!}
          bill={bill.data}
          pending={save.isPending}
          error={errorMessage(save.error)}
          onSubmit={(input) =>
            save.mutate(input, {
              onSuccess: (saved) =>
                navigate(`/bills/${saved.id}`, {
                  state: { message: `Bill ${saved.number_text} saved.` },
                }),
            })
          }
          actions={
            <Link to={back} className={buttonClasses("secondary")}>
              Cancel
            </Link>
          }
        />
      )}
    </div>
  );
}
