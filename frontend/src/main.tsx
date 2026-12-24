import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ApiError } from "./api";
import { AccountPage, AuthPage, ProjectsPage, Shell } from "./layout";
import { Result } from "./components";
import { Explorer, LogDetail, ErrorGroup, ErrorGroups } from "./logs";
import { Incidents, IncidentPage } from "./incidents";
import { Ingestion, Settings } from "./settings";
import "./styles.css";

const Overview = lazy(() => import("./overview"));

const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      retry: (attempt, error) =>
        attempt < 1 && (!(error instanceof ApiError) || error.status >= 500),
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<AuthPage key="login" />} />
          <Route
            path="/register"
            element={<AuthPage key="register" register />}
          />
          <Route element={<Shell />}>
            <Route index element={<Navigate to="/projects" replace />} />
            <Route path="/projects" element={<ProjectsPage />} />
            <Route path="/account" element={<AccountPage />} />
            <Route path="/p/:projectId">
              <Route
                index
                element={
                  <Suspense fallback={<Result pending>{null}</Result>}>
                    <Overview />
                  </Suspense>
                }
              />
              <Route path="logs" element={<Explorer />} />
              <Route path="logs/:logId" element={<LogDetail />} />
              <Route path="groups" element={<ErrorGroups />} />
              <Route path="groups/:fingerprint" element={<ErrorGroup />} />
              <Route path="incidents" element={<Incidents />} />
              <Route path="incidents/:incidentId" element={<IncidentPage />} />
              <Route path="ingestion" element={<Ingestion />} />
              <Route path="settings" element={<Settings />} />
            </Route>
            <Route path="*" element={<Navigate to="/projects" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
