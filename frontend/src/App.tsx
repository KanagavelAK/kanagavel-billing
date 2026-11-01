import type { ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router";

import { AppLayout, PageHeader } from "./components/AppLayout";
import { Alert, FullPageSpinner } from "./components/ui";
import { useSetupStatus } from "./features/auth/api";
import { ForgotPasswordPage } from "./features/auth/ForgotPasswordPage";
import { LoginPage } from "./features/auth/LoginPage";
import { RequireAuth } from "./features/auth/RequireAuth";
import { ResetPasswordPage } from "./features/auth/ResetPasswordPage";
import { BillEditPage } from "./features/bills/BillEditPage";
import { BillListPage } from "./features/bills/BillListPage";
import { BillViewPage } from "./features/bills/BillViewPage";
import { DashboardPage } from "./features/dashboard/DashboardPage";
import { BackupsSettings } from "./features/backup/BackupsPage";
import { MaterialsSettings } from "./features/materials/MaterialsSettings";
import { PartyEditPage } from "./features/parties/PartyEditPage";
import { PartyListPage } from "./features/parties/PartyListPage";
import { ImportPage } from "./features/import/ImportPage";
import { GmailPage } from "./features/mail/GmailPage";
import { AccountSettings, BusinessSettings, SettingsLayout } from "./features/settings/SettingsPage";
import { PaymentsPage } from "./features/payments/PaymentsPage";
import { OldPurchasesPage } from "./features/purchases/OldPurchasesPage";
import { PurchaseEditPage } from "./features/purchases/PurchaseEditPage";
import { PurchaseListPage } from "./features/purchases/PurchaseListPage";
import { PurchaseViewPage } from "./features/purchases/PurchaseViewPage";
import { GstPage } from "./features/reports/GstPage";
import {
  PartyHistoryPage,
  PartyReport,
  PurchaseRegister,
  ReportsLayout,
  SalesRegister,
} from "./features/reports/ReportsPage";
import { SetupPage } from "./features/setup/SetupPage";
import { errorMessage } from "./lib/api";

/** Sends everyone to /setup until the first-run setup is done, and away from it after. */
function SetupGate({ children }: { children: ReactNode }) {
  const status = useSetupStatus();
  const { pathname } = useLocation();
  if (status.isPending) return <FullPageSpinner />;
  if (status.isError) {
    return (
      <div className="mx-auto max-w-md p-6">
        <Alert tone="error">{errorMessage(status.error)}</Alert>
      </div>
    );
  }
  const onSetup = pathname === "/setup";
  if (status.data.setup_required && !onSetup) return <Navigate to="/setup" replace />;
  if (!status.data.setup_required && onSetup) return <Navigate to="/" replace />;
  return children;
}

function NotFound() {
  return <PageHeader title="Page not found" description="This page doesn't exist yet." />;
}

export function App() {
  return (
    <SetupGate>
      <Routes>
        <Route path="/setup" element={<SetupPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route element={<RequireAuth />}>
          <Route element={<AppLayout />}>
            <Route index element={<DashboardPage />} />
            <Route path="bills" element={<BillListPage />} />
            <Route path="bills/new" element={<BillEditPage />} />
            <Route path="bills/import" element={<ImportPage />} />
            <Route path="bills/:id" element={<BillViewPage />} />
            <Route path="bills/:id/edit" element={<BillEditPage />} />
            <Route path="payments" element={<PaymentsPage />} />
            <Route path="purchases" element={<PurchaseListPage />} />
            <Route path="purchases/new" element={<PurchaseEditPage />} />
            <Route path="purchases/old" element={<OldPurchasesPage />} />
            <Route path="purchases/:id" element={<PurchaseViewPage />} />
            <Route path="purchases/:id/edit" element={<PurchaseEditPage />} />
            <Route path="companies" element={<PartyListPage kind="companies" />} />
            <Route path="companies/:id" element={<PartyEditPage kind="companies" />} />
            <Route path="suppliers" element={<PartyListPage kind="suppliers" />} />
            <Route path="suppliers/:id" element={<PartyEditPage kind="suppliers" />} />
            <Route path="gst" element={<GstPage />} />
            <Route path="reports" element={<ReportsLayout />}>
              <Route index element={<Navigate to="sales" replace />} />
              <Route path="sales" element={<SalesRegister />} />
              <Route path="purchases" element={<PurchaseRegister />} />
              <Route path="customers" element={<PartyReport side="customers" />} />
              <Route path="suppliers" element={<PartyReport side="suppliers" />} />
            </Route>
            <Route path="reports/customers/:id" element={<PartyHistoryPage side="customers" />} />
            <Route path="reports/suppliers/:id" element={<PartyHistoryPage side="suppliers" />} />
            <Route path="gmail" element={<GmailPage />} />
            <Route path="settings" element={<SettingsLayout />}>
              <Route index element={<BusinessSettings />} />
              <Route path="account" element={<AccountSettings />} />
              <Route path="materials" element={<MaterialsSettings />} />
              <Route path="backups" element={<BackupsSettings />} />
              {/* Gmail used to be a Settings tab; keep old links working. */}
              <Route path="email" element={<Navigate to="/gmail" replace />} />
            </Route>
            <Route path="*" element={<NotFound />} />
          </Route>
        </Route>
      </Routes>
    </SetupGate>
  );
}
