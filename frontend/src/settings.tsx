import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Upload } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, query, send, useApi } from "./api";
import {
  Confirm,
  CopyButton,
  date,
  Empty,
  Heading,
  number,
  Panel,
  Result,
} from "./components";
import { projectPaths } from "./logs";
import type { Project, Rules } from "./types";

type Key = { id: string; name: string; prefix: string; created_at: string };
type Summary = {
  accepted: number;
  duplicates: number;
  rejected: number;
  errors: { record: number; reason: string }[];
};
const ruleFields: {
  key: Exclude<keyof Rules, "enabled" | "auto_incidents">;
  name: string;
  step: number;
  min: number;
  max: number;
}[] = [
  {
    key: "window_minutes",
    name: "Evaluation window (minutes)",
    step: 1,
    min: 5,
    max: 120,
  },
  {
    key: "historical_windows",
    name: "Historical windows",
    step: 1,
    min: 2,
    max: 48,
  },
  {
    key: "minimum_samples",
    name: "Minimum samples per period",
    step: 1,
    min: 5,
    max: 100000,
  },
  {
    key: "error_rate_ratio",
    name: "Increase ratio",
    step: 0.1,
    min: 1.1,
    max: 100,
  },
  {
    key: "rate_floor",
    name: "Minimum error rate (0–1)",
    step: 0.001,
    min: 0.001,
    max: 1,
  },
  {
    key: "critical_count",
    name: "Critical error threshold",
    step: 1,
    min: 2,
    max: 10000,
  },
  {
    key: "service_count",
    name: "Service error threshold",
    step: 1,
    min: 2,
    max: 100000,
  },
  {
    key: "cooldown_minutes",
    name: "Cooldown (minutes)",
    step: 1,
    min: 5,
    max: 1440,
  },
];

export function Ingestion() {
  const { projectId } = useParams();
  const { path, base } = projectPaths(projectId);
  const cache = useQueryClient();
  const form = useRef<HTMLFormElement>(null);
  const [language, setLanguage] = useState("cURL");
  const endpoint = location.origin + "/api/ingest/" + projectId;
  const payload =
    '{"severity":"INFO","message":"Service started","service":"gateway","environment":"production"}';
  const snippets: Record<string, string> = {
    cURL:
      "curl -X POST '" +
      endpoint +
      "' \\\n  -H \"Authorization: Bearer $LOGLENS_KEY\" \\\n  -H 'Content-Type: application/json' \\\n  --data '" +
      payload +
      "'",
    Python:
      "import json, os, urllib.request\n\npayload = " +
      payload +
      "\nrequest = urllib.request.Request(\n    '" +
      endpoint +
      "',\n    data=json.dumps(payload).encode(),\n    headers={'Authorization': 'Bearer ' + os.environ['LOGLENS_KEY'],\n             'Content-Type': 'application/json'},\n)\nwith urllib.request.urlopen(request) as response:\n    print(response.read().decode())",
    JavaScript:
      "const response = await fetch('" +
      endpoint +
      "', {\n  method: 'POST',\n  headers: {\n    Authorization: 'Bearer ' + process.env.LOGLENS_KEY,\n    'Content-Type': 'application/json',\n  },\n  body: JSON.stringify(" +
      payload +
      "),\n});\nif (!response.ok) throw new Error('Ingestion failed: ' + response.status);\nconsole.log(await response.json());",
    "File upload":
      "Save the following line to sample.jsonl and upload it using the form above.\n\n" +
      payload,
  };
  const upload = useMutation({
    mutationFn: (body: FormData) =>
      api<Summary>(path + "/upload", { method: "POST", body }),
    onSuccess: async () => {
      form.current?.reset();
      await cache.invalidateQueries({
        predicate: ({ queryKey }) => String(queryKey[0]).startsWith(path + "/"),
      });
    },
  });
  const data = upload.data;
  return (
    <>
      <Heading
        title="Ingestion"
        description="Upload a log file or send events from your services."
      />
      <Panel title="Upload logs">
        <form
          ref={form}
          className="form-stack"
          onSubmit={(event) => {
            event.preventDefault();
            upload.mutate(new FormData(event.currentTarget));
          }}
        >
          <label>
            Log file
            <input
              type="file"
              name="file"
              required
              accept=".json,.jsonl,.csv,.log,.txt"
            />
          </label>
          <small>UTF-8 files · JSON, JSONL, CSV, LOG, TXT</small>
          <button className="primary" disabled={upload.isPending}>
            <Upload size={15} />
            {upload.isPending ? "Uploading…" : "Upload logs"}
          </button>
          <Result error={upload.error}>{null}</Result>
          {data && (
            <div role="status" className="notice">
              <strong>
                {number(data.accepted)} accepted · {number(data.duplicates)}{" "}
                duplicates · {number(data.rejected)} rejected
              </strong>
              {!!data.errors.length && (
                <ul>
                  {data.errors.map((item) => (
                    <li key={item.record}>
                      Record {item.record}: {item.reason}
                    </li>
                  ))}
                </ul>
              )}
              <Link to={base + "/logs"}>Open Log Explorer</Link>
            </div>
          )}
        </form>
      </Panel>
      <Panel
        title="Send logs via API"
        action={
          <Link to={base + "/settings"}>
            <KeyRound size={15} />
            Manage keys
          </Link>
        }
      >
        <div className="form-stack">
          <p>
            Set <code>LOGLENS_KEY</code> on your server. Send a single object or
            an array of objects.
          </p>
          <div className="actions">
            {Object.keys(snippets).map((tab) => (
              <button
                key={tab}
                aria-pressed={language === tab}
                onClick={() => setLanguage(tab)}
              >
                {tab}
              </button>
            ))}
            <CopyButton
              key={language}
              value={language === "File upload" ? payload : snippets[language]}
            />
          </div>
          <pre>{snippets[language]}</pre>
        </div>
      </Panel>
    </>
  );
}

export function Settings() {
  const { projectId } = useParams();
  const { path } = projectPaths(projectId);
  const project = useApi<Project>(path);
  const keys = useApi<Key[]>(path + "/keys");
  const cache = useQueryClient();
  const navigate = useNavigate();
  const [issued, setIssued] = useState("");
  const [revokeName, setRevokeName] = useState<Key>();
  const [deleteProject, setDeleteProject] = useState(false);
  const [retentionDraft, setRetentionDraft] = useState<number | null>();
  const update = useMutation({
    mutationFn: (payload: unknown) => send<Project>(path, "PUT", payload),
    onSuccess: async (row) => {
      setRetentionDraft(undefined);
      cache.setQueryData([path], row);
      await cache.invalidateQueries({ queryKey: ["/projects"] });
    },
  });
  const keyForm = useRef<HTMLFormElement>(null);
  const generate = useMutation({
    mutationFn: (name: string) =>
      send<Key & { key: string }>(path + "/keys", "POST", { name }),
    onSuccess: (item) => {
      setIssued(item.key);
      keyForm.current?.reset();
      void keys.refetch();
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) => send(path + "/keys/" + id, "DELETE"),
    onSuccess: () => {
      setIssued("");
      setRevokeName(undefined);
      void keys.refetch();
    },
  });
  const remove = useMutation({
    mutationFn: (name: string) =>
      send(path + query({ confirm: name }), "DELETE"),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: ["/projects"] });
      navigate("/projects");
    },
  });
  const row = project.data;
  const retention =
    retentionDraft === undefined ? row?.retention_days : retentionDraft;
  const needsConfirmation =
    !!row && !!retention && retention !== row.retention_days;
  return (
    <div key={projectId}>
      <Heading
        title="Project Settings"
        description="Configure ingestion, anomaly detection, and data retention."
      />
      <Result
        pending={project.isPending}
        error={project.error}
        retry={project.refetch}
      >
        {row && (
          <>
            <Panel title="Project and retention">
              <form
                className="form-stack"
                onSubmit={(event) => {
                  event.preventDefault();
                  const fields = new FormData(event.currentTarget);
                  update.mutate({
                    name: fields.get("name"),
                    retention_days: retention,
                    confirm_retention: fields.has("confirm"),
                    redact: fields.has("redact"),
                    rules: {
                      enabled: fields.has("enabled"),
                      auto_incidents: fields.has("auto_incidents"),
                      ...Object.fromEntries(
                        ruleFields.map(({ key }) => [
                          key,
                          Number(fields.get(key)),
                        ]),
                      ),
                    },
                  });
                }}
              >
                <label>
                  Project name
                  <input
                    name="name"
                    defaultValue={row.name}
                    required
                    maxLength={100}
                  />
                </label>
                <label>
                  Keep logs for
                  <select
                    value={retention ?? ""}
                    onChange={(event) =>
                      setRetentionDraft(
                        event.target.value ? Number(event.target.value) : null,
                      )
                    }
                  >
                    <option value="">Forever</option>
                    <option value="7">7 days</option>
                    <option value="30">30 days</option>
                    <option value="90">90 days</option>
                  </select>
                </label>
                <small>
                  The worker permanently deletes expired logs and removes their
                  incident links. Incident timelines and resolutions are
                  retained.
                </small>
                {needsConfirmation && (
                  <label className="check">
                    <input type="checkbox" name="confirm" required />I confirm
                    automatic deletion of logs older than {retention} days.
                  </label>
                )}
                <label className="check">
                  <input
                    type="checkbox"
                    name="redact"
                    defaultChecked={row.redact}
                  />
                  Redact common credentials before storage
                </label>
                <small>
                  Known token and password patterns are covered. Avoid sending
                  secrets in logs.
                </small>
                <fieldset>
                  <legend>Anomaly detection</legend>
                  <label className="check">
                    <input
                      type="checkbox"
                      name="enabled"
                      defaultChecked={row.rules.enabled}
                    />
                    Evaluate anomaly rules
                  </label>
                  <label className="check">
                    <input
                      type="checkbox"
                      name="auto_incidents"
                      defaultChecked={row.rules.auto_incidents}
                    />
                    Create incidents from new anomalies
                  </label>
                  <div className="form-grid">
                    {ruleFields.map(({ key, name, ...bounds }) => (
                      <label key={key}>
                        {name}
                        <input
                          name={key}
                          type="number"
                          defaultValue={row.rules[key]}
                          required
                          {...bounds}
                        />
                      </label>
                    ))}
                  </div>
                </fieldset>
                <button className="primary" disabled={update.isPending}>
                  Save project settings
                </button>
                <Result error={update.error}>{null}</Result>
                {update.isSuccess && (
                  <small role="status">Project settings saved.</small>
                )}
              </form>
            </Panel>
            <Panel title="Ingestion API keys">
              <form
                ref={keyForm}
                className="form-inline"
                onSubmit={(event) => {
                  event.preventDefault();
                  generate.mutate(
                    String(new FormData(event.currentTarget).get("name")),
                  );
                }}
              >
                <label>
                  Key name
                  <input name="name" required maxLength={100} />
                </label>
                <button className="primary" disabled={generate.isPending}>
                  <KeyRound size={16} />
                  Generate key
                </button>
              </form>
              <Result error={generate.error}>{null}</Result>
              {issued && (
                <div className="notice key-notice" role="status">
                  <strong>Copy this key now. It is displayed once.</strong>
                  <code>{issued}</code>
                  <div className="actions">
                    <CopyButton value={issued} />
                    <button onClick={() => setIssued("")}>Dismiss</button>
                  </div>
                </div>
              )}
              <Result
                pending={keys.isPending}
                error={keys.error}
                retry={keys.refetch}
              >
                {keys.data?.length ? (
                  <ul className="ranked keys">
                    {keys.data.map((item) => (
                      <li key={item.id}>
                        <div>
                          <strong>{item.name}</strong>
                          <small>
                            {item.prefix}… · {date(item.created_at)}
                          </small>
                        </div>
                        <button
                          onClick={() => {
                            revoke.reset();
                            setRevokeName(item);
                          }}
                        >
                          Revoke
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <Empty title="No ingestion keys" />
                )}
              </Result>
            </Panel>
            <Panel title="Delete project">
              <div className="form-stack">
                <p>
                  Deleting this project permanently removes its logs, ingestion
                  keys, incidents, and settings.
                </p>
                <button
                  className="danger"
                  onClick={() => {
                    remove.reset();
                    setDeleteProject(true);
                  }}
                >
                  Delete project
                </button>
              </div>
            </Panel>
            {revokeName && (
              <Confirm
                title="Revoke ingestion key?"
                body="Clients using this key will immediately lose ingestion access."
                expected={revokeName.name}
                busy={revoke.isPending}
                error={revoke.error}
                onCancel={() => setRevokeName(undefined)}
                onConfirm={() => revoke.mutate(revokeName.id)}
              />
            )}
            {deleteProject && (
              <Confirm
                title="Delete project?"
                body="All data associated with the project will be permanently removed."
                expected={row.name}
                busy={remove.isPending}
                error={remove.error}
                onCancel={() => setDeleteProject(false)}
                onConfirm={() => remove.mutate(row.name)}
              />
            )}
          </>
        )}
      </Result>
    </div>
  );
}
