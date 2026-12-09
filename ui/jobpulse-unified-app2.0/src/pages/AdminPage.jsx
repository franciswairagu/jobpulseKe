import React, { useCallback, useEffect, useState } from "react";
import {
  Activity, AlertCircle, BriefcaseBusiness, CheckCircle2, Database, RefreshCw, Search, Users,
} from "lucide-react";
import {
  CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { COLORS, FONTS } from "../lib/theme";
import {
  getAdminJobs, getAdminMarketSeries, getAdminOverview, getAdminUsers, updateAdminJobStatus,
} from "../api/client";

const STATUSES = ["AVAILABLE", "EXPIRED", "FILLED", "REMOVED", "UNKNOWN"];
const PAGE_SIZE = 12;
const EMPTY_SKILLS = [];
const DEMAND_COLORS = ["#FA510F", "#2563EB", "#059669", "#9333EA", "#D97706", "#0891B2", "#DB2777", "#4F46E5"];
const DEMAND_AXIS_LIMITS = [0.5, 1, 2, 5, 10, 25, 50, 75, 100];

function getAutoDemandAxisMax(series) {
  const maxDemand = Math.max(0, ...series.flatMap(({ points }) => points.map(({ demand_pct }) => demand_pct)));
  return DEMAND_AXIS_LIMITS.find((limit) => limit >= maxDemand) ?? 100;
}

function formatDate(value, emptyLabel = "No sign-in recorded") {
  if (!value) return emptyLabel;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "Unknown";
  return parsed.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function Pagination({ page, total, loading, onPageChange }) {
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  return (
    <div className="flex items-center justify-between gap-3 border-t px-5 py-4 text-xs"
      style={{ borderColor: COLORS.borderLight, color: COLORS.textMuted }}>
      <span>{total ? `${(page - 1) * PAGE_SIZE + 1}–${Math.min(page * PAGE_SIZE, total)} of ${total.toLocaleString()}` : "0 results"}</span>
      <div className="flex items-center gap-2">
        <button onClick={() => onPageChange((current) => Math.max(1, current - 1))} disabled={page <= 1 || loading}
          className="rounded-lg border px-3 py-1.5 disabled:opacity-40" style={{ borderColor: COLORS.border }}>Previous</button>
        <span>Page {page} of {totalPages}</span>
        <button onClick={() => onPageChange((current) => Math.min(totalPages, current + 1))} disabled={page >= totalPages || loading}
          className="rounded-lg border px-3 py-1.5 disabled:opacity-40" style={{ borderColor: COLORS.border }}>Next</button>
      </div>
    </div>
  );
}

function MetricCard({ icon: Icon, label, value, detail }) {
  return (
    <div className="rounded-2xl border bg-white p-5" style={{ borderColor: COLORS.border }}>
      <div className="flex items-center gap-2">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl" style={{ background: COLORS.lightBlue }}>
          <Icon size={17} style={{ color: COLORS.accent }} />
        </span>
        <span className="text-sm" style={{ color: COLORS.textSecondary }}>{label}</span>
      </div>
      <p className="mt-4 text-2xl font-bold" style={{ color: COLORS.textDark, fontFamily: FONTS.display }}>
        {Number(value || 0).toLocaleString()}
      </p>
      <p className="mt-1 text-xs" style={{ color: COLORS.textMuted }}>{detail}</p>
    </div>
  );
}

function StatusBadge({ status }) {
  const isAvailable = status === "AVAILABLE";
  const isExpired = status === "EXPIRED";
  return (
    <span
      className="inline-flex rounded-full px-2.5 py-1 text-[11px] font-semibold"
      style={{
        color: isAvailable ? "#047857" : isExpired ? "#B91C1C" : COLORS.textSecondary,
        background: isAvailable ? COLORS.successLight : isExpired ? COLORS.errorLight : COLORS.surfaceTertiary,
      }}
    >
      {status}
    </span>
  );
}

function AdminPage() {
  const [overview, setOverview] = useState(null);
  const [marketSeries, setMarketSeries] = useState(null);
  const [quarterWindow, setQuarterWindow] = useState(12);
  const [demandType, setDemandType] = useState("skills");
  const [demandAxisScale, setDemandAxisScale] = useState("auto");
  const [selectedSkillNames, setSelectedSkillNames] = useState([]);
  const [selectedRoleNames, setSelectedRoleNames] = useState([]);
  const [users, setUsers] = useState([]);
  const [usersTotal, setUsersTotal] = useState(0);
  const [userActivity, setUserActivity] = useState("enabled");
  const [userPage, setUserPage] = useState(1);
  const [userQueryInput, setUserQueryInput] = useState("");
  const [userQuery, setUserQuery] = useState("");
  const [jobs, setJobs] = useState([]);
  const [total, setTotal] = useState(0);
  const [queryInput, setQueryInput] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("ALL");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [overviewLoading, setOverviewLoading] = useState(true);
  const [marketLoading, setMarketLoading] = useState(true);
  const [usersLoading, setUsersLoading] = useState(true);
  const [pendingJobId, setPendingJobId] = useState(null);
  const [error, setError] = useState("");

  const loadOverview = useCallback(async () => {
    setOverviewLoading(true);
    setError("");
    try {
      setOverview(await getAdminOverview());
    } catch (requestError) {
      setError(requestError.message || "Unable to load platform metrics.");
    } finally {
      setOverviewLoading(false);
    }
  }, []);

  const loadMarketSeries = useCallback(async () => {
    setMarketLoading(true);
    setError("");
    try {
      setMarketSeries(await getAdminMarketSeries(quarterWindow));
    } catch (requestError) {
      setError(requestError.message || "Unable to load quarterly market data.");
    } finally {
      setMarketLoading(false);
    }
  }, [quarterWindow]);

  const loadJobs = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const result = await getAdminJobs({ query, status, page, limit: PAGE_SIZE });
      setJobs(result.jobs);
      setTotal(result.total);
    } catch (requestError) {
      setError(requestError.message || "Unable to load job listings.");
    } finally {
      setLoading(false);
    }
  }, [page, query, status]);

  const loadUsers = useCallback(async () => {
    setUsersLoading(true);
    setError("");
    try {
      const result = await getAdminUsers({
        query: userQuery,
        activity: userActivity,
        page: userPage,
        limit: PAGE_SIZE,
      });
      setUsers(result.users);
      setUsersTotal(result.total);
    } catch (requestError) {
      setError(requestError.message || "Unable to load user accounts.");
    } finally {
      setUsersLoading(false);
    }
  }, [userActivity, userPage, userQuery]);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  useEffect(() => {
    loadMarketSeries();
  }, [loadMarketSeries]);

  const skillSeries = marketSeries?.skills ?? EMPTY_SKILLS;
  const roleSeries = marketSeries?.roles ?? EMPTY_SKILLS;

  useEffect(() => {
    if (skillSeries.length === 0) {
      setSelectedSkillNames([]);
      return;
    }
    setSelectedSkillNames((current) => {
      const availableNames = new Set(skillSeries.map(({ name }) => name));
      const retained = current.filter((name) => availableNames.has(name));
      return retained.length ? retained : skillSeries.slice(0, 5).map(({ name }) => name);
    });
  }, [skillSeries]);

  useEffect(() => {
    if (roleSeries.length === 0) {
      setSelectedRoleNames([]);
      return;
    }
    setSelectedRoleNames((current) => {
      const availableNames = new Set(roleSeries.map(({ name }) => name));
      const retained = current.filter((name) => availableNames.has(name));
      return retained.length ? retained : roleSeries.slice(0, 5).map(({ name }) => name);
    });
  }, [roleSeries]);

  useEffect(() => {
    loadJobs();
  }, [loadJobs]);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  const applySearch = (event) => {
    event.preventDefault();
    setPage(1);
    setQuery(queryInput.trim());
  };

  const applyUserSearch = (event) => {
    event.preventDefault();
    setUserPage(1);
    setUserQuery(userQueryInput.trim());
  };

  const refreshAll = () => Promise.all([
    loadOverview(),
    loadMarketSeries(),
    loadJobs(),
    loadUsers(),
  ]);

  const changeJobStatus = async (jobId, nextStatus) => {
    setPendingJobId(jobId);
    setError("");
    try {
      await updateAdminJobStatus(jobId, nextStatus);
      await Promise.all([loadJobs(), loadOverview()]);
    } catch (requestError) {
      setError(requestError.message || "Unable to update this job.");
    } finally {
      setPendingJobId(null);
    }
  };

  const statusCounts = overview?.status_counts || {};
  const sourceCounts = overview?.source_counts || [];
  const quarterData = marketSeries?.quarters || [];
  const postingCoverage = marketSeries?.posted_date_coverage;
  const postedWindowTotal = quarterData.reduce((sum, point) => sum + point.posted_count, 0);
  const demandSeries = demandType === "skills" ? skillSeries : roleSeries;
  const selectedDemandNames = demandType === "skills" ? selectedSkillNames : selectedRoleNames;
  const setSelectedDemandNames = demandType === "skills" ? setSelectedSkillNames : setSelectedRoleNames;
  const selectedDemand = demandSeries.filter(({ name }) => selectedDemandNames.includes(name));
  const demandAxisMax = demandAxisScale === "auto"
    ? getAutoDemandAxisMax(selectedDemand)
    : Number(demandAxisScale);
  const demandChartData = quarterData.map((quarter, quarterIndex) => {
    const point = { label: quarter.label };
    selectedDemand.forEach((series, seriesIndex) => {
      point[`series_${seriesIndex}`] = series.points[quarterIndex]?.demand_pct ?? 0;
    });
    return point;
  });
  const demandTypeLabel = demandType === "skills" ? "skills" : "exact job titles";
  const peakQuarter = quarterData.reduce(
    (peak, point) => point.posted_count > (peak?.posted_count ?? -1) ? point : peak,
    null,
  );
  const latestQuarter = quarterData[quarterData.length - 1];
  const previousQuarter = quarterData[quarterData.length - 2];
  const quarterGrowth = previousQuarter?.posted_count
    ? ((latestQuarter.posted_count - previousQuarter.posted_count) / previousQuarter.posted_count) * 100
    : null;

  return (
    <div className="space-y-6">
      {error && (
        <div role="alert" className="flex items-center justify-between gap-3 rounded-xl border px-4 py-3 text-sm"
          style={{ borderColor: "#FECACA", background: COLORS.errorLight, color: "#B91C1C" }}>
          <span>{error}</span>
          <button onClick={refreshAll} className="shrink-0 font-semibold underline">Retry</button>
        </div>
      )}

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5" aria-label="Platform overview">
        <MetricCard icon={BriefcaseBusiness} label="Total job listings" value={overview?.total_jobs} detail="All recorded listing statuses" />
        <MetricCard icon={CheckCircle2} label="Available jobs" value={overview?.available_jobs} detail="Visible to job seekers" />
        <MetricCard icon={AlertCircle} label="Expired jobs" value={statusCounts.EXPIRED} detail="Hidden from job seekers" />
        <MetricCard icon={Users} label="Enabled accounts" value={overview?.enabled_users} detail={`${Number(overview?.total_users || 0).toLocaleString()} total accounts`} />
        <MetricCard icon={Activity} label="Signed in · 30 days" value={overview?.recent_users_30d} detail="Accounts with a recorded sign-in" />
      </section>

      <section className="overflow-hidden rounded-2xl border bg-white" style={{ borderColor: COLORS.border }}>
        <div className="flex flex-col gap-3 border-b p-5 sm:flex-row sm:items-center sm:justify-between"
          style={{ borderColor: COLORS.borderLight }}>
          <div>
            <h2 className="text-base font-semibold" style={{ color: COLORS.textDark }}>Quarterly job market timeline</h2>
            <p className="mt-1 text-xs" style={{ color: COLORS.textMuted }}>
              Observed listings only; posting date and JobPulse discovery date are shown separately.
            </p>
          </div>
          <label className="flex items-center gap-2 text-xs" style={{ color: COLORS.textSecondary }}>
            Complete quarters
            <select value={quarterWindow} onChange={(event) => setQuarterWindow(Number(event.target.value))}
              aria-label="Quarterly time-series window" className="rounded-lg border bg-white px-2.5 py-2 text-sm"
              style={{ borderColor: COLORS.border, color: COLORS.textDark }}>
              {[8, 12, 20].map((value) => <option key={value} value={value}>{value} quarters</option>)}
            </select>
          </label>
        </div>

        <div className="grid gap-4 border-b p-5 sm:grid-cols-2 xl:grid-cols-4" style={{ borderColor: COLORS.borderLight }}>
          <div>
            <p className="text-xs" style={{ color: COLORS.textMuted }}>Dated listings in period</p>
            <p className="mt-1 text-xl font-bold" style={{ color: COLORS.textDark }}>{postedWindowTotal.toLocaleString()}</p>
          </div>
          <div>
            <p className="text-xs" style={{ color: COLORS.textMuted }}>Peak quarter by posting date</p>
            <p className="mt-1 text-xl font-bold" style={{ color: COLORS.textDark }}>
              {peakQuarter ? `${peakQuarter.label} · ${peakQuarter.posted_count.toLocaleString()}` : "—"}
            </p>
          </div>
          <div>
            <p className="text-xs" style={{ color: COLORS.textMuted }}>Latest quarter change</p>
            <p className="mt-1 text-xl font-bold" style={{
              color: quarterGrowth == null ? COLORS.textDark : quarterGrowth >= 0 ? "#047857" : "#B91C1C",
            }}>
              {quarterGrowth == null ? "—" : `${quarterGrowth > 0 ? "+" : ""}${quarterGrowth.toFixed(1)}%`}
            </p>
            <p className="mt-1 text-xs" style={{ color: COLORS.textMuted }}>
              {latestQuarter && previousQuarter ? `${latestQuarter.label} vs ${previousQuarter.label}` : "No comparison available"}
            </p>
          </div>
          <div>
            <p className="text-xs" style={{ color: COLORS.textMuted }}>Posting-date coverage</p>
            <p className="mt-1 text-xl font-bold" style={{ color: COLORS.textDark }}>
              {postingCoverage ? `${postingCoverage.coverage_pct}%` : "—"}
            </p>
            <p className="mt-1 text-xs" style={{ color: COLORS.textMuted }}>
              {postingCoverage ? `${postingCoverage.missing_posted_at.toLocaleString()} listings lack a posting date` : "Loading date coverage"}
            </p>
          </div>
        </div>

        <div className="p-5">
          {marketLoading && <p className="py-16 text-center text-sm" style={{ color: COLORS.textMuted }}>Loading quarterly series...</p>}
          {!marketLoading && quarterData.length > 0 && (
            <div className="h-[320px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={quarterData} margin={{ top: 8, right: 16, left: -12, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={COLORS.borderLight} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: COLORS.textMuted }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: COLORS.textMuted }} />
                  <Tooltip
                    contentStyle={{ borderRadius: 12, borderColor: COLORS.border, fontSize: 12 }}
                    formatter={(value, name) => [Number(value).toLocaleString(), name]}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line type="monotone" dataKey="posted_count" name="By source posting date"
                    stroke={COLORS.accent} strokeWidth={2.5} dot={{ r: 3 }} activeDot={{ r: 5 }} />
                  <Line type="monotone" dataKey="discovered_count" name="JobPulse record date"
                    stroke="#2563EB" strokeWidth={2.5} dot={{ r: 3 }} activeDot={{ r: 5 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
          {!marketLoading && quarterData.length === 0 && (
            <p className="py-16 text-center text-sm" style={{ color: COLORS.textMuted }}>No quarterly data is available.</p>
          )}
          <p className="mt-3 text-xs leading-relaxed" style={{ color: COLORS.textMuted }}>
            Includes all listing statuses and only complete quarters through {marketSeries?.completed_through || "—"}.
            Missing source posting dates are excluded from that series; JobPulse discovery uses each record’s creation timestamp.
          </p>

          <div className="mt-6 border-t pt-5" style={{ borderColor: COLORS.borderLight }}>
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex flex-col gap-1">
                <h3 className="text-sm font-semibold" style={{ color: COLORS.textDark }}>Demand over time</h3>
                <p className="text-xs" style={{ color: COLORS.textMuted }}>
                  Share of dated job postings matching each {demandType === "skills" ? "skill" : "job title"} in the quarter.
                  {demandType === "roles" ? " Titles retain seniority and other wording." : " Compare up to eight leading skills."}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <div className="inline-flex self-start rounded-lg border p-1 sm:self-auto" role="group" aria-label="Demand chart type"
                  style={{ borderColor: COLORS.border }}>
                  {[
                    { value: "skills", label: "Skills" },
                    { value: "roles", label: "Roles" },
                  ].map((option) => (
                    <button
                      key={option.value}
                      type="button"
                      aria-pressed={demandType === option.value}
                      onClick={() => setDemandType(option.value)}
                      className="rounded-md px-3 py-1.5 text-xs font-medium"
                      style={{
                        background: demandType === option.value ? COLORS.lightBlue : "transparent",
                        color: demandType === option.value ? COLORS.accent : COLORS.textSecondary,
                      }}
                    >
                      {option.label}
                    </button>
                  ))}
                </div>
                <label className="flex items-center gap-2 text-xs" style={{ color: COLORS.textSecondary }}>
                  Y-axis max
                  <select
                    value={demandAxisScale}
                    onChange={(event) => setDemandAxisScale(event.target.value)}
                    aria-label="Demand chart y-axis maximum"
                    className="rounded-lg border bg-white px-2.5 py-2 text-sm"
                    style={{ borderColor: COLORS.border, color: COLORS.textDark }}
                  >
                    <option value="auto">Auto-fit</option>
                    {DEMAND_AXIS_LIMITS.map((limit) => (
                      <option key={limit} value={limit}>{limit}%</option>
                    ))}
                  </select>
                </label>
              </div>
            </div>
            {demandSeries.length > 0 && (
              <fieldset className="mt-4 flex flex-wrap gap-x-4 gap-y-2">
                <legend className="sr-only">Select {demandTypeLabel} to show in the quarterly demand chart</legend>
                {demandSeries.map((series, index) => {
                  const checked = selectedDemandNames.includes(series.name);
                  return (
                    <label key={series.name} className="inline-flex cursor-pointer items-center gap-2 text-xs"
                      style={{ color: COLORS.textSecondary }}>
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={checked && selectedDemandNames.length === 1}
                        onChange={() => setSelectedDemandNames((current) => (
                          current.includes(series.name)
                            ? current.filter((name) => name !== series.name)
                            : [...current, series.name]
                        ))}
                        className="h-3.5 w-3.5 rounded"
                        style={{ accentColor: DEMAND_COLORS[index % DEMAND_COLORS.length] }}
                      />
                      <span>{series.name}</span>
                    </label>
                  );
                })}
              </fieldset>
            )}
            {demandSeries.length > 0 && selectedDemand.length > 0 && (
              <div className="mt-4 h-[290px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={demandChartData} margin={{ top: 8, right: 16, left: -12, bottom: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={COLORS.borderLight} />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: COLORS.textMuted }} />
                    <YAxis
                      domain={[0, demandAxisMax]}
                      allowDataOverflow={demandAxisScale !== "auto"}
                      tickFormatter={(value) => `${value}%`}
                      tick={{ fontSize: 11, fill: COLORS.textMuted }}
                    />
                    <Tooltip
                      contentStyle={{ borderRadius: 12, borderColor: COLORS.border, fontSize: 12 }}
                      formatter={(value, name) => [`${Number(value).toFixed(1)}% of postings`, name]}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    {selectedDemand.map((series, index) => (
                      <Line
                        key={series.name}
                        type="monotone"
                        dataKey={`series_${index}`}
                        name={series.name}
                        stroke={DEMAND_COLORS[index % DEMAND_COLORS.length]}
                        strokeWidth={2.5}
                        dot={{ r: 3 }}
                        activeDot={{ r: 5 }}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
            {!marketLoading && demandSeries.length === 0 && (
              <p className="py-12 text-center text-sm" style={{ color: COLORS.textMuted }}>
                No {demandTypeLabel} data is available for listings with posting dates in this period.
              </p>
            )}
          </div>
        </div>
      </section>

      <section className="overflow-hidden rounded-2xl border bg-white" style={{ borderColor: COLORS.border }}>
        <div className="flex flex-col gap-4 border-b p-5 sm:flex-row sm:items-center sm:justify-between"
          style={{ borderColor: COLORS.borderLight }}>
          <div>
            <h2 className="text-base font-semibold" style={{ color: COLORS.textDark }}>User accounts</h2>
            <p className="mt-1 text-xs" style={{ color: COLORS.textMuted }}>
              Account enabled state and most recent successful Google sign-in.
            </p>
          </div>
          <select value={userActivity} onChange={(event) => { setUserActivity(event.target.value); setUserPage(1); }}
            aria-label="Filter user accounts" className="rounded-xl border bg-white px-3 py-2.5 text-sm"
            style={{ borderColor: COLORS.border, color: COLORS.textDark }}>
            <option value="enabled">Enabled accounts</option>
            <option value="recent">Signed in · 30 days</option>
            <option value="all">All accounts</option>
          </select>
        </div>

        <form onSubmit={applyUserSearch} className="flex gap-3 border-b p-4" style={{ borderColor: COLORS.borderLight }}>
          <label className="flex min-w-0 flex-1 items-center gap-2 rounded-xl border px-3 py-2.5"
            style={{ borderColor: COLORS.border }}>
            <Search size={16} style={{ color: COLORS.textMuted }} />
            <input value={userQueryInput} onChange={(event) => setUserQueryInput(event.target.value)}
              placeholder="Search name or email" aria-label="Search users"
              className="min-w-0 flex-1 bg-transparent text-sm outline-none" style={{ color: COLORS.textDark }} />
          </label>
          <button type="submit" className="rounded-xl px-4 py-2.5 text-sm font-semibold text-white"
            style={{ background: COLORS.accent }}>Search</button>
        </form>

        <div className="overflow-x-auto">
          <table className="w-full min-w-[620px] text-left text-sm">
            <thead style={{ background: COLORS.surfaceSecondary, color: COLORS.textMuted }}>
              <tr>
                <th className="px-5 py-3 font-medium">User</th>
                <th className="px-4 py-3 font-medium">Account status</th>
                <th className="px-4 py-3 font-medium">Joined</th>
                <th className="px-5 py-3 font-medium">Last sign-in</th>
              </tr>
            </thead>
            <tbody>
              {usersLoading && <tr><td colSpan="4" className="px-5 py-12 text-center" style={{ color: COLORS.textMuted }}>Loading users...</td></tr>}
              {!usersLoading && users.length === 0 && <tr><td colSpan="4" className="px-5 py-12 text-center" style={{ color: COLORS.textMuted }}>No users match this filter.</td></tr>}
              {!usersLoading && users.map((account) => (
                <tr key={account.id} className="border-t" style={{ borderColor: COLORS.borderLight }}>
                  <td className="px-5 py-4">
                    <p className="font-semibold" style={{ color: COLORS.textDark }}>{account.name || "Unnamed user"}</p>
                    <p className="mt-1 text-xs" style={{ color: COLORS.textMuted }}>{account.email}</p>
                  </td>
                  <td className="px-4 py-4">
                    <span className="rounded-full px-2.5 py-1 text-[11px] font-semibold"
                      style={{
                        background: account.is_active ? COLORS.successLight : COLORS.errorLight,
                        color: account.is_active ? "#047857" : "#B91C1C",
                      }}>
                      {account.is_active ? "Enabled" : "Disabled"}
                    </span>
                  </td>
                  <td className="px-4 py-4 text-xs" style={{ color: COLORS.textSecondary }}>{formatDate(account.created_at, "Unknown")}</td>
                  <td className="px-5 py-4 text-xs" style={{ color: account.last_login_at ? COLORS.textSecondary : COLORS.textMuted }}>
                    {formatDate(account.last_login_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Pagination page={userPage} total={usersTotal} loading={usersLoading} onPageChange={setUserPage} />
      </section>

      <section className="grid gap-5 xl:grid-cols-[minmax(0,1.7fr)_minmax(260px,0.8fr)]">
        <div className="overflow-hidden rounded-2xl border bg-white" style={{ borderColor: COLORS.border }}>
          <div className="flex flex-col gap-4 border-b p-5 sm:flex-row sm:items-center sm:justify-between"
            style={{ borderColor: COLORS.borderLight }}>
            <div>
              <h2 className="text-base font-semibold" style={{ color: COLORS.textDark }}>Job listings</h2>
              <p className="mt-1 text-xs" style={{ color: COLORS.textMuted }}>Expired listings are hidden from job seekers and tracked here by deadline.</p>
            </div>
            <button onClick={refreshAll} disabled={loading || overviewLoading || marketLoading || usersLoading}
              className="inline-flex items-center justify-center gap-2 rounded-xl border px-3 py-2 text-sm font-medium disabled:opacity-50"
              style={{ borderColor: COLORS.border, color: COLORS.textSecondary }}>
              <RefreshCw size={15} className={loading ? "animate-spin" : ""} /> Refresh
            </button>
          </div>

          <form onSubmit={applySearch} className="flex flex-col gap-3 border-b p-4 sm:flex-row"
            style={{ borderColor: COLORS.borderLight }}>
            <label className="flex min-w-0 flex-1 items-center gap-2 rounded-xl border px-3 py-2.5"
              style={{ borderColor: COLORS.border }}>
              <Search size={16} style={{ color: COLORS.textMuted }} />
              <input value={queryInput} onChange={(event) => setQueryInput(event.target.value)}
                placeholder="Search title, company, source, country" aria-label="Search job listings"
                className="min-w-0 flex-1 bg-transparent text-sm outline-none" style={{ color: COLORS.textDark }} />
            </label>
            <select value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); }}
              aria-label="Filter by job status" className="rounded-xl border bg-white px-3 py-2.5 text-sm"
              style={{ borderColor: COLORS.border, color: COLORS.textDark }}>
              <option value="ALL">All statuses</option>
              {STATUSES.map((value) => <option key={value} value={value}>{value}</option>)}
            </select>
            <button type="submit" className="rounded-xl px-4 py-2.5 text-sm font-semibold text-white"
              style={{ background: COLORS.accent }}>Search</button>
          </form>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead style={{ background: COLORS.surfaceSecondary, color: COLORS.textMuted }}>
                <tr>
                  <th className="px-5 py-3 font-medium">Listing</th>
                  <th className="px-4 py-3 font-medium">Location</th>
                  <th className="px-4 py-3 font-medium">Source</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-5 py-3 font-medium">Update status</th>
                </tr>
              </thead>
              <tbody>
                {loading && (
                  <tr><td colSpan="5" className="px-5 py-12 text-center" style={{ color: COLORS.textMuted }}>Loading listings...</td></tr>
                )}
                {!loading && jobs.length === 0 && (
                  <tr><td colSpan="5" className="px-5 py-12 text-center" style={{ color: COLORS.textMuted }}>No job listings match these filters.</td></tr>
                )}
                {!loading && jobs.map((job) => (
                  <tr key={job.id} className="border-t" style={{ borderColor: COLORS.borderLight }}>
                    <td className="px-5 py-4">
                      <p className="max-w-[260px] truncate font-semibold" style={{ color: COLORS.textDark }}>{job.title}</p>
                      <p className="mt-1 text-xs" style={{ color: COLORS.textMuted }}>{job.company || "Unknown company"}</p>
                      <p className="mt-1 text-xs" style={{ color: COLORS.textMuted }}>
                        Deadline: {formatDate(job.expires_at, "Not provided")}
                      </p>
                    </td>
                    <td className="px-4 py-4 text-xs" style={{ color: COLORS.textSecondary }}>
                      {[job.city, job.country].filter(Boolean).join(", ") || "Not specified"}
                    </td>
                    <td className="px-4 py-4 text-xs" style={{ color: COLORS.textSecondary }}>{job.source}</td>
                    <td className="px-4 py-4"><StatusBadge status={job.status} /></td>
                    <td className="px-5 py-4">
                      <select value={job.status} disabled={pendingJobId === job.id}
                        onChange={(event) => changeJobStatus(job.id, event.target.value)}
                        aria-label={`Update status for ${job.title}`}
                        className="rounded-lg border bg-white px-2 py-1.5 text-xs disabled:opacity-50"
                        style={{ borderColor: COLORS.border, color: COLORS.textDark }}>
                        {STATUSES.map((value) => <option key={value} value={value}>{value}</option>)}
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <Pagination page={page} total={total} loading={loading} onPageChange={setPage} />
        </div>

        <aside className="space-y-5">
          <div className="rounded-2xl border bg-white p-5" style={{ borderColor: COLORS.border }}>
            <div className="mb-4 flex items-center gap-2">
              <Activity size={17} style={{ color: COLORS.accent }} />
              <h2 className="text-base font-semibold" style={{ color: COLORS.textDark }}>Listing status</h2>
            </div>
            <div className="space-y-3">
              {STATUSES.map((value) => (
                <div key={value} className="flex items-center justify-between text-sm">
                  <span style={{ color: COLORS.textSecondary }}>{value}</span>
                  <span className="font-semibold tabular-nums" style={{ color: COLORS.textDark }}>
                    {Number(statusCounts[value] || 0).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border bg-white p-5" style={{ borderColor: COLORS.border }}>
            <h2 className="text-base font-semibold" style={{ color: COLORS.textDark }}>Top job sources</h2>
            <div className="mt-4 space-y-4">
              {sourceCounts.length === 0 && <p className="text-sm" style={{ color: COLORS.textMuted }}>No source data available.</p>}
              {sourceCounts.map(({ source, count }) => {
                const max = sourceCounts[0]?.count || 1;
                return (
                  <div key={source}>
                    <div className="mb-1.5 flex justify-between gap-3 text-xs">
                      <span className="truncate" style={{ color: COLORS.textSecondary }}>{source}</span>
                      <span className="font-semibold tabular-nums" style={{ color: COLORS.textDark }}>{count.toLocaleString()}</span>
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full" style={{ background: COLORS.surfaceTertiary }}>
                      <div className="h-full rounded-full" style={{ width: `${Math.max(4, (count / max) * 100)}%`, background: COLORS.accent }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </aside>
      </section>
    </div>
  );
}

export default AdminPage;
