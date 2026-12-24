import { useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  ArrowDownToLine,
  ChevronDown,
  CircleAlert,
  DatabaseZap,
  Layers3,
  ListFilter,
  Menu,
  Moon,
  Plus,
  ScanLine,
  Settings2,
  Sun,
  X,
} from "lucide-react";
import {
  Link,
  Navigate,
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
  useParams,
} from "react-router-dom";
import { ApiError, send, useApi } from "./api";
import { Empty, Heading, Result } from "./components";
import type { Account, Project } from "./types";

export function Brand() {
  return (
    <Link to="/projects" className="brand" aria-label="LogLens home">
      <span>
        <ScanLine size={21} />
      </span>
      LogLens
    </Link>
  );
}

export function AuthPage({ register = false }: { register?: boolean }) {
  const navigate = useNavigate();
  const cache = useQueryClient();
  const mutation = useMutation({
    mutationFn: (form: FormData) =>
      send<Account>(
        "/auth/" + (register ? "register" : "login"),
        "POST",
        Object.fromEntries(form),
      ),
    onSuccess: (account) => {
      cache.clear();
      cache.setQueryData(["/auth/me"], account);
      navigate("/projects", { replace: true });
    },
  });
  return (
    <main className="auth-shell">
      <div className="auth-art">
        <Brand />
        <div className="auth-message">
          <Activity size={39} />
          <strong>See what happened.</strong>
          <p>
            Search application logs, understand recurring errors, and
            investigate incidents in one workspace.
          </p>
        </div>
        <small>Self-hosted observability for software teams</small>
      </div>
      <div className="auth-form">
        <div>
          <h1>{register ? "Create your account" : "Sign in to LogLens"}</h1>
          <p>
            {register
              ? "Set up your LogLens workspace."
              : "Continue to your projects."}
          </p>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              mutation.mutate(new FormData(event.currentTarget));
            }}
          >
            {register && (
              <label>
                Name
                <input
                  name="name"
                  required
                  maxLength={100}
                  autoComplete="name"
                />
              </label>
            )}
            <label>
              Email
              <input
                name="email"
                type="email"
                required
                maxLength={254}
                autoComplete="email"
              />
            </label>
            <label>
              Password
              <input
                name="password"
                type="password"
                required
                minLength={register ? 12 : 1}
                maxLength={256}
                autoComplete={register ? "new-password" : "current-password"}
              />
            </label>
            {register && <small>Use at least 12 characters.</small>}
            <Result error={mutation.error}>{null}</Result>
            <button className="primary" disabled={mutation.isPending}>
              {register ? "Create account" : "Sign in"}
            </button>
          </form>
          <p>
            {register ? "Already registered? " : "New to LogLens? "}
            <Link to={register ? "/login" : "/register"}>
              {register ? "Sign in" : "Create an account"}
            </Link>
          </p>
        </div>
      </div>
    </main>
  );
}

const navigation = [
  ["", "Overview", Activity],
  ["logs", "Log Explorer", ListFilter],
  ["groups", "Error Groups", Layers3],
  ["incidents", "Incidents", CircleAlert],
  ["ingestion", "Ingestion", ArrowDownToLine],
  ["settings", "Project Settings", Settings2],
] as const;

export function Shell() {
  const account = useApi<Account>("/auth/me");
  const projects = useApi<Project[]>("/projects", !!account.data);
  const { projectId } = useParams();
  const current = projects.data?.find((project) => project.id === projectId);
  const navigate = useNavigate();
  const location = useLocation();
  const cache = useQueryClient();
  const [theme, setTheme] = useState(
    localStorage.getItem("loglens-theme") === "light" ? "light" : "dark",
  );
  const drawer = useState(false);
  const [open, setOpen] = drawer;
  const drawerClose = useRef<HTMLButtonElement>(null);
  const drawerToggle = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("loglens-theme", theme);
  }, [theme]);
  useEffect(() => {
    setOpen(false);
  }, [location.pathname, setOpen]);
  useEffect(() => {
    if (!open) return;
    drawerClose.current?.focus();
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    const desktop = window.matchMedia("(min-width: 801px)");
    const resized = () => {
      if (desktop.matches) setOpen(false);
    };
    document.addEventListener("keydown", close);
    desktop.addEventListener("change", resized);
    return () => {
      document.removeEventListener("keydown", close);
      desktop.removeEventListener("change", resized);
      drawerToggle.current?.focus();
    };
  }, [open, setOpen]);
  const logout = useMutation({
    mutationFn: () => send("/auth/logout", "POST"),
    onSuccess: () => {
      cache.clear();
      navigate("/login", { replace: true });
    },
  });
  if (account.error instanceof ApiError && account.error.status === 401)
    return <Navigate to="/login" replace />;
  if (!account.data)
    return (
      <main className="standalone">
        <Result
          pending={account.isPending}
          error={account.error}
          retry={account.refetch}
        >
          {null}
        </Result>
      </main>
    );
  const base = "/p/" + projectId;
  return (
    <div className="shell">
      {open && (
        <button
          className="drawer-overlay"
          aria-label="Close navigation"
          onClick={() => setOpen(false)}
        />
      )}
      <aside
        id="navigation"
        className={open ? "sidebar open" : "sidebar"}
        aria-label="Workspace navigation"
      >
        <div className="brand-row">
          <Brand />
          <button
            ref={drawerClose}
            className="mobile"
            aria-label="Close navigation"
            onClick={() => setOpen(false)}
          >
            <X size={17} />
          </button>
        </div>
        <label className="switch">
          <span>Project</span>
          <div>
            <DatabaseZap size={17} />
            <select
              aria-label="Switch project"
              value={current?.id ?? ""}
              onChange={(event) =>
                navigate(
                  event.target.value ? "/p/" + event.target.value : "/projects",
                )
              }
            >
              <option value="">All projects</option>
              {projects.data?.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name}
                </option>
              ))}
            </select>
            <ChevronDown size={15} />
          </div>
        </label>
        <nav>
          {current ? (
            navigation.map(([route, label, Icon]) => (
              <NavLink
                end={!route}
                key={route}
                to={base + (route ? "/" + route : "")}
              >
                <Icon size={17} />
                {label}
              </NavLink>
            ))
          ) : (
            <NavLink to="/projects">
              <Layers3 size={17} />
              Projects
            </NavLink>
          )}
        </nav>
        <div className="sidebar-bottom">
          <details className="account-menu">
            <summary>
              <span className="avatar">
                {account.data.name.slice(0, 2).toUpperCase()}
              </span>
              <span>
                <b>{account.data.name}</b>
                <small>{account.data.email}</small>
              </span>
              <ChevronDown size={15} />
            </summary>
            <div className="account-actions">
              <Link to="/account">Account settings</Link>
              <button
                onClick={() => logout.mutate()}
                disabled={logout.isPending}
              >
                Sign out
              </button>
            </div>
          </details>
          <Result error={logout.error}>{null}</Result>
        </div>
      </aside>
      <div className="main-area" inert={open}>
        <div className="topbar">
          <div>
            <button
              ref={drawerToggle}
              className="mobile"
              onClick={() => setOpen(!open)}
              aria-label="Toggle navigation"
              aria-controls="navigation"
              aria-expanded={open}
            >
              <Menu size={19} />
            </button>
            <Link to="/projects">Workspace</Link>
            {current && (
              <>
                <span className="slash">/</span>
                <span>{current.name}</span>
                {current.demo && (
                  <span className="demo-label">Demonstration data</span>
                )}
              </>
            )}
          </div>
          <button
            className="icon-button"
            title={theme === "dark" ? "Light theme" : "Dark theme"}
            aria-label={theme === "dark" ? "Light theme" : "Dark theme"}
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
          >
            {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
          </button>
        </div>
        <main className="content">
          <Result
            error={projects.error}
            pending={projects.isPending}
            retry={projects.refetch}
          >
            {projectId && !current ? (
              <Empty title="Project unavailable">
                <Link to="/projects">Browse projects</Link>
              </Empty>
            ) : (
              <Outlet key={projectId} />
            )}
          </Result>
        </main>
      </div>
    </div>
  );
}

export function ProjectsPage() {
  const cache = useQueryClient();
  const navigate = useNavigate();
  const projects = useApi<Project[]>("/projects");
  const create = useMutation({
    mutationFn: (name: string) => send<Project>("/projects", "POST", { name }),
    onSuccess: async (project) => {
      await cache.invalidateQueries({ queryKey: ["/projects"] });
      navigate("/p/" + project.id);
    },
  });
  return (
    <>
      <Heading
        title="Projects"
        description="Choose a project or create one to start collecting logs."
      />
      <form
        className="panel form-inline"
        onSubmit={(event) => {
          event.preventDefault();
          create.mutate(
            String(new FormData(event.currentTarget).get("name")).trim(),
          );
        }}
      >
        <label>
          Project name
          <input
            name="name"
            required
            maxLength={100}
            placeholder="e.g. Checkout API"
          />
        </label>
        <button className="primary" disabled={create.isPending}>
          <Plus size={16} />
          Create project
        </button>
      </form>
      <Result error={create.error}>{null}</Result>
      <div className="project-grid">
        {projects.data?.map((project) => (
          <Link
            className="project-card"
            key={project.id}
            to={"/p/" + project.id}
          >
            <DatabaseZap size={22} />
            <strong>{project.name}</strong>
            {project.demo && <small>Demonstration data</small>}
          </Link>
        ))}
      </div>
      {projects.data?.length === 0 && (
        <Empty title="No projects yet">
          <p>
            Create your first project to upload logs or configure an API key.
          </p>
        </Empty>
      )}
    </>
  );
}

export function AccountPage() {
  const account = useApi<Account>("/auth/me");
  const cache = useQueryClient();
  const update = useMutation({
    mutationFn: (name: string) => send<Account>("/auth/me", "PUT", { name }),
    onSuccess: (data) => cache.setQueryData(["/auth/me"], data),
  });
  const passwordForm = useRef<HTMLFormElement>(null);
  const updatePassword = useMutation({
    mutationFn: (fields: FormData) =>
      send("/auth/password", "PUT", Object.fromEntries(fields)),
    onSuccess: () => passwordForm.current?.reset(),
  });
  return (
    <>
      <Heading
        title="Account settings"
        description="Manage your LogLens profile."
      />
      {account.data && (
        <form
          className="panel form-stack narrow"
          onSubmit={(event) => {
            event.preventDefault();
            update.mutate(
              String(new FormData(event.currentTarget).get("name")),
            );
          }}
        >
          <label>
            Name
            <input
              name="name"
              defaultValue={account.data.name}
              required
              maxLength={100}
            />
          </label>
          <label>
            Email
            <input readOnly value={account.data.email} />
          </label>
          <Result error={update.error}>{null}</Result>
          {update.isSuccess && <p role="status">Profile saved.</p>}
          <button className="primary" disabled={update.isPending}>
            Save profile
          </button>
        </form>
      )}
      <form
        ref={passwordForm}
        className="panel form-stack narrow"
        onSubmit={(event) => {
          event.preventDefault();
          updatePassword.mutate(new FormData(event.currentTarget));
        }}
      >
        <h2>Change password</h2>
        <label>
          Current password
          <input
            type="password"
            name="current"
            autoComplete="current-password"
            required
            maxLength={256}
          />
        </label>
        <label>
          New password
          <input
            type="password"
            name="replacement"
            autoComplete="new-password"
            required
            minLength={12}
            maxLength={256}
          />
        </label>
        <small>
          Use at least 12 characters. Changing your password signs out other
          sessions.
        </small>
        <button disabled={updatePassword.isPending}>Change password</button>
        <Result error={updatePassword.error}>{null}</Result>
        {updatePassword.isSuccess && <p role="status">Password changed.</p>}
      </form>
    </>
  );
}
