import React, { useCallback, useEffect, useState } from "react";
import { Activity, BriefcaseBusiness, CheckCircle2, Database, RefreshCw, Search, Users } from "lucide-react";
import { COLORS, FONTS } from "../lib/theme";
import { getAdminJobs, getAdminOverview, updateAdminJobStatus } from "../api/client";

const STATUSES = ["AVAILABLE", "EXPIRED", "FILLED", "REMOVED", "UNKNOWN"];
const PAGE_SIZE = 12;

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
  return (
    <span
      className="inline-flex rounded-full px-2.5 py-1 text-[11px] font-semibold"
      style={{
        color: isAvailable ? "#047857" : COLORS.textSecondary,
        background: isAvailable ? COLORS.successLight : COLORS.surfaceTertiary,
      }}
    >
      {status}
    </span>
  );
}

function AdminPage() {
  const [overview, setOverview] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [total, setTotal] = useState(0);
  const [queryInput, setQueryInput] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("ALL");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [pendingJobId, setPendingJobId] = useState(null);
  const [error, setError] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [nextOverview, result] = await Promise.all([
        getAdminOverview(),
        getAdminJobs({ query, status, page, limit: PAGE_SIZE }),
      ]);
      setOverview(nextOverview);
      setJobs(result.jobs);
      setTotal(result.total);
    } catch (requestError) {
      setError(requestError.message || "Unable to load admin data.");
    } finally {
      setLoading(false);
    }
  }, [page, query, status]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const applySearch = (event) => {
    event.preventDefault();
    setPage(1);
    setQuery(queryInput.trim());
  };

  const changeJobStatus = async (jobId, nextStatus) => {
    setPendingJobId(jobId);
    setError("");
    try {
      await updateAdminJobStatus(jobId, nextStatus);
      await loadData();
    } catch (requestError) {
      setError(requestError.message || "Unable to update this job.");
    } finally {
      setPendingJobId(null);
    }
  };

  const statusCounts = overview?.status_counts || {};
  const sourceCounts = overview?.source_counts || [];
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="space-y-6">
      {error && (
        <div role="alert" className="flex items-center justify-between gap-3 rounded-xl border px-4 py-3 text-sm"
          style={{ borderColor: "#FECACA", background: COLORS.errorLight, color: "#B91C1C" }}>
          <span>{error}</span>
          <button onClick={loadData} className="shrink-0 font-semibold underline">Retry</button>
        </div>
      )}

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Platform overview">
        <MetricCard icon={BriefcaseBusiness} label="Total job listings" value={overview?.total_jobs} detail="All recorded listing statuses" />
        <MetricCard icon={CheckCircle2} label="Available jobs" value={overview?.available_jobs} detail="Visible to job seekers" />
        <MetricCard icon={Users} label="Active accounts" value={overview?.active_users} detail={`${Number(overview?.total_users || 0).toLocaleString()} total accounts`} />
        <MetricCard icon={Database} label="Job sources" value={overview?.source_count} detail="Distinct data providers" />
      </section>

      <section className="grid gap-5 xl:grid-cols-[minmax(0,1.7fr)_minmax(260px,0.8fr)]">
        <div className="overflow-hidden rounded-2xl border bg-white" style={{ borderColor: COLORS.border }}>
          <div className="flex flex-col gap-4 border-b p-5 sm:flex-row sm:items-center sm:justify-between"
            style={{ borderColor: COLORS.borderLight }}>
            <div>
              <h2 className="text-base font-semibold" style={{ color: COLORS.textDark }}>Job listings</h2>
              <p className="mt-1 text-xs" style={{ color: COLORS.textMuted }}>Search, review, and update listing status.</p>
            </div>
            <button onClick={loadData} disabled={loading}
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

          <div className="flex items-center justify-between gap-3 border-t px-5 py-4 text-xs"
            style={{ borderColor: COLORS.borderLight, color: COLORS.textMuted }}>
            <span>{total ? `${(page - 1) * PAGE_SIZE + 1}–${Math.min(page * PAGE_SIZE, total)} of ${total.toLocaleString()} listings` : "0 listings"}</span>
            <div className="flex items-center gap-2">
              <button onClick={() => setPage((current) => Math.max(1, current - 1))} disabled={page <= 1 || loading}
                className="rounded-lg border px-3 py-1.5 disabled:opacity-40" style={{ borderColor: COLORS.border }}>Previous</button>
              <span>Page {page} of {totalPages}</span>
              <button onClick={() => setPage((current) => Math.min(totalPages, current + 1))} disabled={page >= totalPages || loading}
                className="rounded-lg border px-3 py-1.5 disabled:opacity-40" style={{ borderColor: COLORS.border }}>Next</button>
            </div>
          </div>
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
