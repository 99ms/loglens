import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowUpRight,
  Download,
  Search,
  Trash2,
} from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { query, send, useApi } from "./api";
import {
  Confirm,
  CopyButton,
  date,
  Empty,
  Heading,
  levels,
  localTime,
  LogTable,
  number,
  Pagination,
  Panel,
  Pill,
  Result,
} from "./components";
import type { Group, Log, LogRow, Page } from "./types";

export function projectPaths(id: string | undefined) {
  return { path: "/projects/" + id, base: "/p/" + id };
}

const filterNames = [
  "q",
  "severity",
  "service",
  "environment",
  "exception_type",
  "start",
  "end",
  "fingerprint",
  "sort",
];
const optionFields = {
  service: "Service",
  environment: "Environment",
  exception_type: "Exception type",
} as const;
type Options = Record<keyof typeof optionFields, string[]>;

export function usePaging() {
  const [params, setParams] = useSearchParams();
  const page = Math.min(
    10000,
    Math.max(1, Number.parseInt(params.get("page") ?? "1") || 1),
  );
  return {
    page,
    change: (next: number) =>
      setParams((current) => {
        const result = new URLSearchParams(current);
        if (next <= 1) result.delete("page");
        else result.set("page", String(next));
        return result;
      }),
  };
}

export function LogSearch({
  value,
  onSearch,
}: {
  value: string;
  onSearch: (value: string) => void;
}) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  useEffect(() => {
    if (draft === value) return;
    const timer = window.setTimeout(() => onSearch(draft.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [draft, value, onSearch]);
  return (
    <label className="search">
      <Search size={17} />
      <input
        aria-label="Search logs"
        placeholder="Search messages, services, or exceptions"
        value={draft}
        maxLength={300}
        onChange={(event) => setDraft(event.target.value)}
      />
    </label>
  );
}

export function Explorer() {
  const { projectId } = useParams();
  const { path, base } = projectPaths(projectId);
  const [params, setParams] = useSearchParams();
  const [confirm, setConfirm] = useState(false);
  const [deleted, setDeleted] = useState<number>();
  const { page, change } = usePaging();
  const cache = useQueryClient();
  const filters = Object.fromEntries(
    filterNames.flatMap((key) =>
      params.has(key) ? [[key, params.get(key)!]] : [],
    ),
  );
  const hasFilters = Object.keys(filters).some((key) => key !== "sort");
  const url = path + "/logs" + query({ ...filters, page });
  const records = useApi<Page<LogRow>>(url);
  const options = useApi<Options>(path + "/log-options");
  const remove = useMutation({
    mutationFn: () =>
      send<{ deleted: number }>(
        path + "/logs" + query({ ...filters, confirm: "DELETE" }),
        "DELETE",
      ),
    onSuccess: async (data) => {
      setConfirm(false);
      setDeleted(data.deleted);
      change(1);
      await cache.invalidateQueries({
        predicate: ({ queryKey }) => String(queryKey[0]).startsWith(path + "/"),
      });
    },
  });
  function changeFilter(key: string, value: string) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        if (value) next.set(key, value);
        else next.delete(key);
        next.delete("page");
        return next;
      },
      { replace: key === "q" },
    );
  }
  return (
    <>
      <Heading
        title="Log Explorer"
        description="Search and inspect logs stored in this project."
      >
        <a
          className="button"
          href={"/api" + path + "/export/csv" + query(filters)}
        >
          <Download size={15} /> CSV
        </a>
        <a
          className="button"
          href={"/api" + path + "/export/json" + query(filters)}
        >
          <Download size={15} /> JSON
        </a>
      </Heading>
      <div className="panel filters">
        <LogSearch
          value={filters.q ?? ""}
          onSearch={(value) => changeFilter("q", value)}
        />
        <div className="filter-row">
          <label>
            Severity
            <select
              value={filters.severity ?? ""}
              onChange={(event) => changeFilter("severity", event.target.value)}
            >
              <option value="">All severities</option>
              <option value="errors">Error and critical</option>
              {levels.map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
          </label>
          {Object.entries(optionFields).map(([key, label]) => {
            const values = Array.from(
              new Set(
                [
                  ...(options.data?.[key as keyof Options] ?? []),
                  filters[key],
                ].filter(Boolean),
              ),
            );
            return (
              <label key={key}>
                {label}
                <select
                  value={filters[key] ?? ""}
                  onChange={(event) => changeFilter(key, event.target.value)}
                >
                  <option value="">All</option>
                  {values.map((value) => (
                    <option key={value}>{value}</option>
                  ))}
                </select>
              </label>
            );
          })}
          <label>
            Sort
            <select
              value={filters.sort ?? "newest"}
              onChange={(event) => changeFilter("sort", event.target.value)}
            >
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
            </select>
          </label>
          {(["start", "end"] as const).map((key) => (
            <label key={key}>
              {key === "start" ? "From" : "To"}
              <input
                type="datetime-local"
                value={
                  filters[key] && Number.isFinite(Date.parse(filters[key]))
                    ? localTime(new Date(filters[key]))
                    : ""
                }
                onChange={(event) =>
                  changeFilter(
                    key,
                    event.target.value
                      ? new Date(event.target.value).toISOString()
                      : "",
                  )
                }
              />
            </label>
          ))}
        </div>
        <div className="actions">
          {filters.fingerprint && (
            <small className="mono">
              Group {filters.fingerprint.slice(0, 12)}
            </small>
          )}
          {hasFilters && (
            <button onClick={() => setParams({})}>Clear filters</button>
          )}
          <button
            className="quiet-danger"
            onClick={() => {
              remove.reset();
              setConfirm(true);
            }}
          >
            <Trash2 size={14} /> Delete{" "}
            {hasFilters ? "matching logs" : "all logs"}
          </button>
        </div>
        <Result error={options.error} retry={options.refetch}>
          {null}
        </Result>
      </div>
      {deleted !== undefined && (
        <p role="status" className="notice">
          Deleted {number(deleted)} logs.
        </p>
      )}
      <Result
        pending={records.isPending}
        error={records.error}
        retry={records.refetch}
      >
        {records.data && (
          <div className="panel">
            <LogTable rows={records.data.items} base={base} expand />
            <Pagination
              page={page}
              next={records.data.has_next}
              change={change}
            />
          </div>
        )}
      </Result>
      {confirm && (
        <Confirm
          title={
            hasFilters ? "Delete matching logs?" : "Delete all project logs?"
          }
          body="This permanently removes the selected logs and their incident links. Incident notes and resolution history are retained."
          expected="DELETE"
          busy={remove.isPending}
          error={remove.error}
          onCancel={() => setConfirm(false)}
          onConfirm={() => remove.mutate()}
        />
      )}
    </>
  );
}

export function LogDetail() {
  const { projectId, logId } = useParams();
  const { path, base } = projectPaths(projectId);
  const record = useApi<Log>(path + "/logs/" + logId);
  const [raw, setRaw] = useState(false);
  const row = record.data;
  const formatted =
    row && JSON.stringify({ ...row, original: undefined }, null, 2);
  return (
    <>
      <Link className="back" to={base + "/logs"}>
        <ArrowLeft size={15} />
        Log Explorer
      </Link>
      <Heading title="Log detail">
        {row && (
          <>
            {row.fingerprint && (
              <Link className="button" to={base + "/groups/" + row.fingerprint}>
                Error group <ArrowUpRight size={14} />
              </Link>
            )}
            <Link
              className="button primary"
              to={
                base +
                "/incidents" +
                query({ log: row.id, fingerprint: row.fingerprint })
              }
            >
              Create incident
            </Link>
          </>
        )}
      </Heading>
      <Result
        pending={record.isPending}
        error={record.error}
        retry={record.refetch}
      >
        {row && (
          <>
            <section className="panel detail">
              <Pill value={row.severity} />
              <h2>{row.message}</h2>
              <dl>
                {Object.entries({
                  Timestamp: date(row.timestamp),
                  Ingested: date(row.ingested_at),
                  Service: row.service,
                  Environment: row.environment,
                  Exception: row.exception_type,
                  "Request ID": row.request_id,
                }).map(([key, value]) => (
                  <div key={key}>
                    <dt>{key}</dt>
                    <dd>{value ?? "Missing"}</dd>
                  </div>
                ))}
              </dl>
              {Object.entries(row.inferred).map(([key, value]) => (
                <small key={key}>
                  {key}: {value}
                </small>
              ))}
            </section>
            {row.stack_trace && (
              <Panel
                title="Stack trace"
                action={<CopyButton value={row.stack_trace} />}
              >
                <pre>{row.stack_trace}</pre>
              </Panel>
            )}
            <Panel
              title="Log contents"
              action={
                <div className="actions">
                  <button aria-pressed={!raw} onClick={() => setRaw(false)}>
                    Formatted
                  </button>
                  <button aria-pressed={raw} onClick={() => setRaw(true)}>
                    Raw
                  </button>
                  <CopyButton value={raw ? row.original : (formatted ?? "")} />
                </div>
              }
            >
              <pre>{raw ? row.original : formatted}</pre>
            </Panel>
          </>
        )}
      </Result>
    </>
  );
}

export function ErrorGroups() {
  const { projectId } = useParams();
  const { path, base } = projectPaths(projectId);
  const { page, change } = usePaging();
  const groups = useApi<Page<Group>>(path + "/groups" + query({ page }));
  return (
    <>
      <Heading
        title="Error Groups"
        description="Investigate recurring errors by fingerprint."
      />
      <Result
        pending={groups.isPending}
        error={groups.error}
        retry={groups.refetch}
      >
        {groups.data && (
          <div className="panel">
            {groups.data.items.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Error</th>
                      <th>Severity</th>
                      <th>Occurrences</th>
                      <th>Services</th>
                      <th>Last seen</th>
                    </tr>
                  </thead>
                  <tbody>
                    {groups.data.items.map((group) => (
                      <tr key={group.fingerprint}>
                        <td className="message-cell">
                          <Link to={base + "/groups/" + group.fingerprint}>
                            <strong>
                              {group.exception_type ?? group.message}
                            </strong>
                            {group.exception_type && (
                              <small>{group.message}</small>
                            )}
                          </Link>
                        </td>
                        <td>
                          <Pill value={group.severity} />
                        </td>
                        <td className="mono">{number(group.count)}</td>
                        <td>{group.services.join(", ") || "—"}</td>
                        <td className="mono">{date(group.last_seen)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty title="No error groups yet">
                <p>ERROR and CRITICAL logs appear here after ingestion.</p>
              </Empty>
            )}
            <Pagination
              page={page}
              next={groups.data.has_next}
              change={change}
            />
          </div>
        )}
      </Result>
    </>
  );
}

export function ErrorGroup() {
  const { projectId, fingerprint } = useParams();
  const { path, base } = projectPaths(projectId);
  const group = useApi<Group>(path + "/groups/" + fingerprint);
  const row = group.data;
  return (
    <>
      <Link className="back" to={base + "/groups"}>
        <ArrowLeft size={15} />
        Error Groups
      </Link>
      <Heading title={row?.exception_type ?? "Error group"}>
        <Link className="button" to={base + "/logs" + query({ fingerprint })}>
          Explore matching logs
        </Link>
        <Link
          className="button primary"
          to={base + "/incidents" + query({ fingerprint })}
        >
          Create incident
        </Link>
      </Heading>
      <Result
        pending={group.isPending}
        error={group.error}
        retry={group.refetch}
      >
        {row && (
          <>
            <section className="panel detail">
              <Pill value={row.severity} />
              <h2>{row.message}</h2>
              <dl>
                {Object.entries({
                  Occurrences: number(row.count),
                  "First seen": date(row.first_seen),
                  "Last seen": date(row.last_seen),
                  Services: row.services.join(", ") || "—",
                  Environments: row.environments.join(", ") || "—",
                  Fingerprint: row.fingerprint,
                }).map(([key, value]) => (
                  <div key={key}>
                    <dt>{key}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            </section>
            <Panel title="Recent matching logs">
              <LogTable rows={row.logs} base={base} />
            </Panel>
          </>
        )}
      </Result>
    </>
  );
}
