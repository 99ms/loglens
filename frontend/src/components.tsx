import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Check,
  Copy,
  Radar,
} from "lucide-react";
import { Link } from "react-router-dom";
import type { LogRow } from "./types";

export const levels = [
  "TRACE",
  "DEBUG",
  "INFO",
  "WARNING",
  "ERROR",
  "CRITICAL",
  "UNKNOWN",
];
export const number = (value: number) => new Intl.NumberFormat().format(value);
export const percent = (value: number) =>
  new Intl.NumberFormat(undefined, {
    style: "percent",
    maximumFractionDigits: 1,
  }).format(value);
export const date = (value?: string | null) =>
  value ? new Date(value).toLocaleString() : "—";
export const localTime = (value: Date) =>
  new Date(value.getTime() - value.getTimezoneOffset() * 60_000)
    .toISOString()
    .slice(0, 16);

export function Heading({
  title,
  children,
  description,
}: {
  title: string;
  children?: ReactNode;
  description?: string;
}) {
  return (
    <header className="heading">
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {children && <div className="actions">{children}</div>}
    </header>
  );
}

export function Result({
  pending,
  error,
  retry,
  children,
}: {
  pending?: boolean;
  error?: Error | null;
  retry?: () => void;
  children: ReactNode;
}) {
  if (pending)
    return (
      <div role="status" aria-label="Loading" className="skeleton">
        <i />
        <i />
        <i />
      </div>
    );
  if (error)
    return (
      <div className="error" role="alert">
        <AlertCircle size={17} />
        <span>{error.message}</span>
        {retry && <button onClick={retry}>Try again</button>}
      </div>
    );
  return children;
}

export function Empty({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <Radar size={22} />
      <strong>{title}</strong>
      {children && <div>{children}</div>}
    </div>
  );
}

export function Pill({ value }: { value: string }) {
  return (
    <span className={"pill tone-" + value.toLowerCase().replaceAll(" ", "-")}>
      <i />
      {value}
    </span>
  );
}

export function Pagination({
  page,
  next,
  change,
}: {
  page: number;
  next: boolean;
  change: (page: number) => void;
}) {
  return (
    <nav aria-label="Result pages" className="pagination">
      <button disabled={page <= 1} onClick={() => change(page - 1)}>
        <ArrowLeft size={14} /> Previous
      </button>
      <span>Page {page}</span>
      <button
        disabled={!next || page >= 10000}
        onClick={() => change(page + 1)}
      >
        Next <ArrowRight size={14} />
      </button>
    </nav>
  );
}

export function CopyButton({
  value,
  label = "Copy",
}: {
  value: string;
  label?: string;
}) {
  const [state, setState] = useState(label);
  return (
    <button
      type="button"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value);
          setState("Copied");
        } catch {
          setState("Copy failed");
        }
      }}
    >
      {state === "Copied" ? <Check size={14} /> : <Copy size={14} />}
      {state}
    </button>
  );
}

export function Confirm({
  title,
  body,
  expected,
  onCancel,
  onConfirm,
  busy,
  error,
}: {
  title: string;
  body: string;
  expected: string;
  onCancel: () => void;
  onConfirm: () => void;
  busy: boolean;
  error: Error | null;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [input, setInput] = useState("");
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      ref={dialog}
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onCancel();
      }}
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (input === expected && !busy) onConfirm();
        }}
      >
        <h2>{title}</h2>
        <p>{body}</p>
        <label>
          Type <strong>{expected}</strong> to continue
          <input
            value={input}
            onChange={(event) => setInput(event.target.value)}
          />
        </label>
        <Result error={error}>{null}</Result>
        <div className="actions">
          <button type="button" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
          <button className="danger" disabled={input !== expected || busy}>
            Delete
          </button>
        </div>
      </form>
    </dialog>
  );
}

export function Panel({
  title,
  action,
  children,
  className = "",
}: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={"panel " + className}>
      <header>
        <h2>{title}</h2>
        {action}
      </header>
      {children}
    </section>
  );
}

export function LogTable({
  rows,
  base,
  expand,
}: {
  rows: LogRow[];
  base: string;
  expand?: boolean;
}) {
  if (!rows.length)
    return (
      <Empty title="No logs match">
        <p>Try widening the date range or changing your filters.</p>
      </Empty>
    );
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Timestamp</th>
            <th>Severity</th>
            <th>Message</th>
            <th>Service</th>
            <th>Environment</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              <td className="mono">{date(row.timestamp)}</td>
              <td>
                <Pill value={row.severity} />
              </td>
              <td className="message-cell">
                {expand ? (
                  <details>
                    <summary>{row.message}</summary>
                    <div className="actions">
                      <Link to={base + "/logs/" + row.id}>Inspect log</Link>
                      {row.fingerprint && (
                        <Link to={base + "/groups/" + row.fingerprint}>
                          Error group
                        </Link>
                      )}
                    </div>
                  </details>
                ) : (
                  <Link to={base + "/logs/" + row.id}>{row.message}</Link>
                )}
              </td>
              <td>{row.service ?? "—"}</td>
              <td>{row.environment ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
