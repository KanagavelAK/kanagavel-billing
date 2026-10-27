import { Navigate, Outlet, useLocation } from "react-router";

import { Alert, FullPageSpinner } from "../../components/ui";
import { errorMessage } from "../../lib/api";
import { useMe } from "./api";

export function RequireAuth() {
  const me = useMe();
  const location = useLocation();
  if (me.isPending) return <FullPageSpinner />;
  if (me.isError) {
    return (
      <div className="mx-auto max-w-md p-6">
        <Alert tone="error">{errorMessage(me.error)}</Alert>
      </div>
    );
  }
  if (!me.data) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <Outlet />;
}
