import "./lib/zod-config"; // first: before any form's rules are made
import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";

import { App } from "./App";
import "./index.css";
import { ApiError } from "./lib/api";

/** The login ended while the app was open (30 days passed, or reset elsewhere): log in again. */
function onApiError(error: unknown) {
  const open = ["/login", "/setup", "/forgot-password", "/reset-password"];
  if (error instanceof ApiError && error.status === 401 && !open.includes(location.pathname)) {
    location.assign("/login");
  }
}

const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError: onApiError }),
  mutationCache: new MutationCache({ onError: onApiError }),
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 30_000 },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
