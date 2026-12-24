import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Plus } from "lucide-react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { query, send, useApi } from "./api";
import {
  date,
  Empty,
  Heading,
  LogTable,
  Pagination,
  Panel,
  Pill,
  Result,
} from "./components";
import { projectPaths, usePaging } from "./logs";
import type { Incident, IncidentDetail, Page, Status } from "./types";

type Alert = {
  id: string;
  rule: string;
  explanation: string;
  created_at: string;
};
const statuses: Status[] = ["Open", "Investigating", "Resolved"];

export function Incidents() {
  const { projectId } = useParams();
  const { path, base } = projectPaths(projectId);
  const [params, setParams] = useSearchParams();
  const { page, change } = usePaging();
  const [creating, setCreating] = useState(false);
  const fingerprint = params.get("fingerprint");
  const log = params.get("log");
  const status = params.get("status") ?? (params.has("active") ? "active" : "");
  const list = useApi<Page<Incident>>(
    path +
      "/incidents" +
      query({
        page,
        status: status === "active" ? null : status,
        active: status === "active" ? "true" : null,
      }),
  );
  const alerts = useApi<Alert[]>(path + "/alerts");
  const cache = useQueryClient();
  const navigate = useNavigate();
  const create = useMutation({
    mutationFn: (form: FormData) =>
      send<Incident>(path + "/incidents", "POST", {
        ...Object.fromEntries(form),
        fingerprint,
        log_ids: log ? [log] : [],
      }),
    onSuccess: (row) => {
      void cache.invalidateQueries({
        predicate: ({ queryKey }) => String(queryKey[0]).startsWith(path + "/"),
      });
      navigate(base + "/incidents/" + row.id);
    },
  });
  return (
    <>
      <Heading
        title="Incidents"
        description="Track investigations, add notes, and record resolutions."
      >
        <button className="primary" onClick={() => setCreating(true)}>
          <Plus size={16} />
          New incident
        </button>
      </Heading>
      {(creating || fingerprint || log) && (
        <Panel title="Create incident">
          <form
            className="form-stack"
            onSubmit={(event) => {
              event.preventDefault();
              create.mutate(new FormData(event.currentTarget));
            }}
          >
            <label>
              Title
              <input name="title" required maxLength={160} />
            </label>
            <label>
              Description
              <textarea name="description" maxLength={10000} rows={3} />
            </label>
            <label>
              Severity
              <select name="severity" defaultValue="ERROR">
                <option>WARNING</option>
                <option>ERROR</option>
                <option>CRITICAL</option>
              </select>
            </label>
            {fingerprint && (
              <small>
                Linked error group <code>{fingerprint.slice(0, 12)}</code>
              </small>
            )}
            {log && (
              <small>
                Linked log <code>{log}</code>
              </small>
            )}
            <Result error={create.error}>{null}</Result>
            <div className="actions">
              <button className="primary" disabled={create.isPending}>
                Create incident
              </button>
              <button
                type="button"
                onClick={() => {
                  setCreating(false);
                  setParams((current) => {
                    const next = new URLSearchParams(current);
                    next.delete("log");
                    next.delete("fingerprint");
                    return next;
                  });
                }}
              >
                Cancel
              </button>
            </div>
          </form>
        </Panel>
      )}
      <Panel
        title="Incident queue"
        action={
          <select
            aria-label="Incident status filter"
            value={status}
            onChange={(event) => {
              const next = new URLSearchParams(params);
              next.delete("active");
              next.delete("status");
              next.delete("page");
              if (event.target.value)
                next.set(
                  event.target.value === "active" ? "active" : "status",
                  event.target.value === "active" ? "true" : event.target.value,
                );
              setParams(next);
            }}
          >
            <option value="">All statuses</option>
            <option value="active">Open and investigating</option>
            {statuses.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        }
      >
        <Result
          pending={list.isPending}
          error={list.error}
          retry={list.refetch}
        >
          {list.data && (
            <>
              {list.data.items.length ? (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Incident</th>
                        <th>Severity</th>
                        <th>Status</th>
                        <th>Updated</th>
                      </tr>
                    </thead>
                    <tbody>
                      {list.data.items.map((item) => (
                        <tr key={item.id}>
                          <td>
                            <Link to={base + "/incidents/" + item.id}>
                              {item.title}
                            </Link>
                          </td>
                          <td>
                            <Pill value={item.severity} />
                          </td>
                          <td>
                            <Pill value={item.status} />
                          </td>
                          <td className="mono">{date(item.updated_at)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <Empty title="No incidents match" />
              )}
              <Pagination
                page={page}
                next={list.data.has_next}
                change={change}
              />
            </>
          )}
        </Result>
      </Panel>
      <Panel title="Detected anomalies">
        <Result
          pending={alerts.isPending}
          error={alerts.error}
          retry={alerts.refetch}
        >
          {alerts.data?.length ? (
            <ol className="timeline">
              {alerts.data.map((item) => (
                <li key={item.id}>
                  <strong>{item.rule.replaceAll("_", " ")}</strong>
                  <time>{date(item.created_at)}</time>
                  <p>{item.explanation}</p>
                </li>
              ))}
            </ol>
          ) : (
            <Empty title="No recent anomalies">
              <Link to={base + "/settings"}>Configure anomaly detection</Link>
            </Empty>
          )}
        </Result>
      </Panel>
    </>
  );
}

export function IncidentPage() {
  const { projectId, incidentId } = useParams();
  const { path, base } = projectPaths(projectId);
  const url = path + "/incidents/" + incidentId;
  const view = useApi<IncidentDetail>(url);
  const item = view.data;
  const cache = useQueryClient();
  const [resolution, setResolution] = useState("");
  const [note, setNote] = useState("");
  const [logId, setLogId] = useState("");
  function invalidate() {
    return cache.invalidateQueries({
      predicate: ({ queryKey }) => String(queryKey[0]).startsWith(path + "/"),
    });
  }
  const transition = useMutation({
    mutationFn: (status: Status) =>
      send(url, "PATCH", {
        status,
        resolution: status === "Resolved" ? resolution : null,
      }),
    onSuccess: async () => {
      setResolution("");
      await invalidate();
    },
  });
  const addNote = useMutation({
    mutationFn: () => send(url + "/notes", "POST", { body: note }),
    onSuccess: async () => {
      setNote("");
      await invalidate();
    },
  });
  const attach = useMutation({
    mutationFn: () => send(url + "/logs", "POST", { log_id: logId }),
    onSuccess: async () => {
      setLogId("");
      await invalidate();
    },
  });
  return (
    <>
      <Link className="back" to={base + "/incidents"}>
        <ArrowLeft size={15} />
        Incidents
      </Link>
      <Heading title={item?.title ?? "Incident detail"}>
        {item && (
          <>
            <Pill value={item.severity} />
            <Pill value={item.status} />
          </>
        )}
      </Heading>
      <Result pending={view.isPending} error={view.error} retry={view.refetch}>
        {item && (
          <>
            <Panel
              title="Investigation"
              action={
                item.fingerprint && (
                  <Link
                    to={
                      base + "/logs" + query({ fingerprint: item.fingerprint })
                    }
                  >
                    Explore matching logs
                  </Link>
                )
              }
            >
              <div className="form-stack">
                {item.description && (
                  <p className="preserve">{item.description}</p>
                )}
                <small>
                  Opened {date(item.created_at)} · Updated{" "}
                  {date(item.updated_at)}
                </small>
                {item.resolution_notes && (
                  <p className="preserve">
                    Resolution · {item.resolution_notes}
                  </p>
                )}
                {item.status === "Resolved" ? (
                  <button
                    onClick={() => transition.mutate("Open")}
                    disabled={transition.isPending}
                  >
                    Reopen incident
                  </button>
                ) : (
                  <form
                    className="form-stack inner"
                    onSubmit={(event) => {
                      event.preventDefault();
                      transition.mutate("Resolved");
                    }}
                  >
                    <label>
                      Resolution notes
                      <textarea
                        required
                        value={resolution}
                        maxLength={10000}
                        onChange={(event) => setResolution(event.target.value)}
                      />
                    </label>
                    <div className="actions">
                      {item.status === "Open" && (
                        <button
                          type="button"
                          onClick={() => transition.mutate("Investigating")}
                          disabled={transition.isPending}
                        >
                          Start investigating
                        </button>
                      )}
                      <button
                        className="primary"
                        disabled={transition.isPending}
                      >
                        Resolve incident
                      </button>
                    </div>
                  </form>
                )}
                <Result error={transition.error}>{null}</Result>
              </div>
            </Panel>
            <Panel title="Associated logs">
              <LogTable rows={item.logs} base={base} />
              <form
                className="form-inline"
                onSubmit={(event) => {
                  event.preventDefault();
                  attach.mutate();
                }}
              >
                <label>
                  Log ID
                  <input
                    required
                    value={logId}
                    onChange={(event) => setLogId(event.target.value.trim())}
                  />
                </label>
                <button disabled={attach.isPending}>Link log</button>
                <Result error={attach.error}>{null}</Result>
              </form>
            </Panel>
            <Panel title="Activity timeline">
              <ol className="timeline">
                {item.activity.map((entry) => (
                  <li key={entry.id}>
                    <strong>
                      {entry.actor} · {entry.kind}
                    </strong>
                    <time>{date(entry.created_at)}</time>
                    <p>{entry.body}</p>
                  </li>
                ))}
              </ol>
              <form
                className="form-stack"
                onSubmit={(event) => {
                  event.preventDefault();
                  addNote.mutate();
                }}
              >
                <label>
                  Internal note
                  <textarea
                    required
                    value={note}
                    maxLength={10000}
                    onChange={(event) => setNote(event.target.value)}
                  />
                </label>
                <button disabled={addNote.isPending}>Add note</button>
                <Result error={addNote.error}>{null}</Result>
              </form>
            </Panel>
          </>
        )}
      </Result>
    </>
  );
}
