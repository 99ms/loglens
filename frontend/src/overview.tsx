import { useState } from "react";
import {
  Activity,
  AlertCircle,
  ArrowDownToLine,
  ArrowUpRight,
  CircleAlert,
  Gauge,
  Layers3,
  TriangleAlert,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Link, useNavigate, useParams } from "react-router-dom";
import { query, useApi } from "./api";
import {
  date,
  Empty,
  Heading,
  localTime,
  number,
  Panel,
  percent,
  Pill,
  Result,
} from "./components";
import type { Analytics } from "./types";

const periods = { "1h": 1, "24h": 24, "7d": 168, "30d": 720 };
type Period = keyof typeof periods | "custom";

function timeLabel(value: string, hours: number) {
  return new Intl.DateTimeFormat(
    undefined,
    hours <= 24
      ? { hour: "2-digit", minute: "2-digit" }
      : { month: "short", day: "numeric" },
  ).format(new Date(value));
}

export default function Overview() {
  const { projectId } = useParams();
  const base = "/p/" + projectId;
  const path = "/projects/" + projectId;
  const navigate = useNavigate();
  const [period, setPeriod] = useState<Period>("24h");
  const [end, setEnd] = useState(() => new Date());
  const [custom, setCustom] = useState<{ start: string; end: string }>();
  const [customStart, setCustomStart] = useState(() =>
    localTime(new Date(Date.now() - 86400_000)),
  );
  const [customEnd, setCustomEnd] = useState(() => localTime(new Date()));
  const hours = period === "custom" ? 48 : periods[period];
  const dates =
    period === "custom" && custom
      ? custom
      : {
          start: new Date(end.getTime() - hours * 3600_000).toISOString(),
          end: end.toISOString(),
        };
  const backend = useApi<Analytics>(path + "/analytics" + query(dates));
  const data = backend.data;
  const logs = (extra: Record<string, string> = {}) =>
    base + "/logs" + query({ ...dates, ...extra });
  const axisHours =
    (Date.parse(dates.end) - Date.parse(dates.start)) / 3600_000;
  return (
    <>
      <Heading
        title="Overview"
        description="Monitor log activity and investigate what's changing in your project."
      >
        <select
          aria-label="Date range"
          value={period}
          onChange={(event) => {
            setPeriod(event.target.value as Period);
            setEnd(new Date());
          }}
        >
          <option value="1h">Last hour</option>
          <option value="24h">Last 24 hours</option>
          <option value="7d">Last 7 days</option>
          <option value="30d">Last 30 days</option>
          <option value="custom">Custom range</option>
        </select>
        <button
          title="Refresh metrics"
          onClick={() => {
            if (period === "custom") void backend.refetch();
            else setEnd(new Date());
          }}
        >
          Refresh
        </button>
        <Link className="button primary" to={base + "/ingestion"}>
          <ArrowDownToLine size={16} /> Ingest logs
        </Link>
      </Heading>
      {period === "custom" && (
        <form
          className="panel form-inline"
          onSubmit={(event) => {
            event.preventDefault();
            setCustom({
              start: new Date(customStart).toISOString(),
              end: new Date(customEnd).toISOString(),
            });
          }}
        >
          <label>
            From
            <input
              type="datetime-local"
              required
              value={customStart}
              onChange={(event) => setCustomStart(event.target.value)}
            />
          </label>
          <label>
            To
            <input
              type="datetime-local"
              required
              value={customEnd}
              onChange={(event) => setCustomEnd(event.target.value)}
            />
          </label>
          <button>Apply range</button>
        </form>
      )}
      <Result
        pending={backend.isPending}
        error={backend.error}
        retry={backend.refetch}
      >
        {data && (
          <>
            <div className="metrics">
              {(
                [
                  [
                    "Total logs",
                    number(data.current.total),
                    data.current.total - data.previous.total,
                    Activity,
                    logs(),
                    "neutral",
                  ],
                  [
                    "Errors",
                    number(data.current.errors),
                    data.current.errors - data.previous.errors,
                    TriangleAlert,
                    logs({ severity: "errors" }),
                    "warning",
                  ],
                  [
                    "Error rate",
                    percent(data.current.rate),
                    (data.current.rate - data.previous.rate) * 100,
                    Gauge,
                    logs({ severity: "errors" }),
                    "accent",
                  ],
                  [
                    "Critical",
                    number(data.current.critical),
                    data.current.critical - data.previous.critical,
                    AlertCircle,
                    logs({ severity: "CRITICAL" }),
                    "critical",
                  ],
                  [
                    "Open incidents",
                    number(data.open_incidents),
                    null,
                    CircleAlert,
                    base + "/incidents?active=true",
                    "warning",
                  ],
                ] as const
              ).map(([label, value, delta, Icon, href, tone]) => (
                <Link className="metric" key={label} to={href}>
                  <div>
                    <span className={"metric-icon " + tone}>
                      <Icon size={16} />
                    </span>
                    <ArrowUpRight size={14} />
                  </div>
                  <span>{label}</span>
                  <strong>{value}</strong>
                  {delta !== null ? (
                    <small title="Change versus the preceding period of the same duration">
                      {delta > 0 ? "+" : ""}
                      {label === "Error rate"
                        ? delta.toFixed(1) + " pp"
                        : number(delta)}{" "}
                      vs prior period
                    </small>
                  ) : (
                    <small>Open or investigating</small>
                  )}
                </Link>
              ))}
            </div>
            {!data.current.total && (
              <div className="notice">
                No logs in this date range.{" "}
                <Link to={base + "/ingestion"}>
                  Upload a file or configure API ingestion
                </Link>
                .
              </div>
            )}
            <div className="dash-grid charts">
              <Panel
                title="Log activity"
                action={
                  <span className="legend">
                    <i /> Volume <i /> Errors
                  </span>
                }
              >
                <div
                  className="chart"
                  aria-label="Log volume and error counts over time"
                >
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart
                      data={data.series}
                      margin={{ top: 12, right: 16, left: -12, bottom: 4 }}
                      onClick={(event) => {
                        const index = data.series.findIndex(
                          (row) => row.time === event.activeLabel,
                        );
                        if (index >= 0)
                          navigate(
                            logs({
                              start: data.series[index].time,
                              end: data.series[index + 1]?.time ?? dates.end,
                            }),
                          );
                      }}
                    >
                      <CartesianGrid vertical={false} stroke="var(--line)" />
                      <XAxis
                        dataKey="time"
                        tickFormatter={(value: string) =>
                          timeLabel(value, axisHours)
                        }
                        axisLine={false}
                        tickLine={false}
                        minTickGap={22}
                        tick={{ fill: "var(--muted)", fontSize: 11 }}
                      />
                      <YAxis
                        allowDecimals={false}
                        axisLine={false}
                        tickLine={false}
                        tick={{ fill: "var(--muted)", fontSize: 11 }}
                      />
                      <Tooltip
                        labelFormatter={(value) => date(String(value))}
                        contentStyle={{
                          background: "var(--surface)",
                          border: "1px solid var(--line)",
                          borderRadius: 8,
                        }}
                      />
                      <Area
                        type="monotone"
                        dataKey="total"
                        name="Volume"
                        stroke="var(--accent)"
                        fill="var(--accent)"
                        fillOpacity={0.13}
                        strokeWidth={2}
                        isAnimationActive={false}
                      />
                      <Area
                        type="monotone"
                        dataKey="errors"
                        name="Errors"
                        stroke="var(--error)"
                        fill="var(--error)"
                        fillOpacity={0.12}
                        strokeWidth={2}
                        isAnimationActive={false}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
                <div className="panel-foot">
                  <Link to={logs()}>
                    Explore this range <ArrowUpRight size={13} />
                  </Link>
                </div>
              </Panel>
              <Panel
                title="Severity distribution"
                action={<Layers3 size={17} />}
              >
                {data.severity.length ? (
                  <div className="distribution">
                    {data.severity.map((row) => (
                      <Link
                        key={row.severity}
                        to={logs({ severity: row.severity })}
                      >
                        <div>
                          <Pill value={row.severity} />
                          <span>
                            {number(row.count)}{" "}
                            <small>
                              {percent(row.count / data.current.total)}
                            </small>
                          </span>
                        </div>
                        <progress
                          aria-label={row.severity + " share"}
                          className={"tone-" + row.severity.toLowerCase()}
                          max={data.current.total}
                          value={row.count}
                        />
                      </Link>
                    ))}
                  </div>
                ) : (
                  <Empty title="No severity data" />
                )}
              </Panel>
            </div>
            <div className="dash-grid detail-panels">
              <Panel
                title="Most frequent errors"
                action={
                  <Link to={base + "/groups"}>
                    Error groups <ArrowUpRight size={13} />
                  </Link>
                }
              >
                {data.groups.length ? (
                  <ul className="ranked">
                    {data.groups.map((row) => (
                      <li key={row.fingerprint}>
                        <Link to={logs({ fingerprint: row.fingerprint })}>
                          <span>{row.message}</span>
                          <b className="mono">{number(row.count)}</b>
                        </Link>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <Empty title="No errors grouped in this range" />
                )}
              </Panel>
              <Panel title="Most affected services">
                {data.services.length ? (
                  <ul className="ranked">
                    {data.services.map((row) => (
                      <li key={row.service}>
                        <Link
                          to={logs({
                            service: row.service,
                            severity: "errors",
                          })}
                        >
                          <span>{row.service}</span>
                          <b className="mono">{number(row.count)}</b>
                        </Link>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <Empty title="No affected services in this range" />
                )}
              </Panel>
              <Panel title="Recent critical logs">
                {data.critical.length ? (
                  <ul className="ranked">
                    {data.critical.map((row) => (
                      <li key={row.id}>
                        <Link to={base + "/logs/" + row.id}>
                          <span>{row.message}</span>
                          <small>{row.service ?? "—"}</small>
                        </Link>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <Empty title="No critical logs in this range" />
                )}
              </Panel>
              <Panel
                title="Recent incidents"
                action={
                  <Link to={base + "/incidents"}>
                    View incidents <ArrowUpRight size={13} />
                  </Link>
                }
              >
                {data.incidents.length ? (
                  <ul className="ranked">
                    {data.incidents.map((row) => (
                      <li key={row.id}>
                        <Link to={base + "/incidents/" + row.id}>
                          <span>{row.title}</span>
                          <Pill value={row.status} />
                        </Link>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <Empty title="No incidents yet" />
                )}
              </Panel>
            </div>
          </>
        )}
      </Result>
    </>
  );
}
