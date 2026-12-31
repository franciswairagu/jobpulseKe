// ---------------------------------------------------------------------------
// API client — calls the real FastAPI backend.
//
// Auth tokens are read from localStorage (set by AuthContext). The Vite dev
// proxy forwards /api/* to http://localhost:8000 so no CORS issues in dev.
// In production, set VITE_API_BASE to the backend URL if the nginx proxy
// is not available (e.g. on Render with separate services).
// ---------------------------------------------------------------------------

import { scoreSkillPriority, computeJobMatch, matchLabel } from "../lib/scoring";
import { jobMatchesAnyRole } from "../lib/roles";
import { computeATSScore } from "../lib/ats";

const API_BASE = import.meta.env.VITE_API_BASE || "";

// ---------------------------------------------------------------------------
// Auth helpers
// ---------------------------------------------------------------------------

function getAuthToken() {
  try {
    const raw = localStorage.getItem("jobpulse_auth");
    if (raw) {
      const { token } = JSON.parse(raw);
      return token;
    }
  } catch {}
  return null;
}

async function parseJSON(response) {
  const text = await response.text();
  if (!text) throw new Error("Server returned an empty response. Please check that the backend is running.");
  const data = JSON.parse(text);
  if (data === null || data === undefined) throw new Error("Server returned an empty response. Please check that the backend is running.");
  return data;
}

// Debounced: several parallel requests can 401 at once — logout only once.
let lastUnauthorizedAt = 0;
function notifyUnauthorized() {
  try {
    const now = Date.now();
    if (now - lastUnauthorizedAt < 1500) return;
    lastUnauthorizedAt = now;
    window.dispatchEvent(new Event("jobpulse:unauthorized"));
  } catch {}
}

async function apiFetch(path, options = {}) {
  const token = getAuthToken();
  const headers = { ...options.headers };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    if (res.status === 401) notifyUnauthorized();
    const body = await parseJSON(res).catch(() => ({}));
    const msg = body?.error?.message || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  if (res.status === 204) return null;
  return parseJSON(res);
}

// ---------------------------------------------------------------------------
// Auth endpoints
// ---------------------------------------------------------------------------

export async function getAuthConfig() {
  return apiFetch("/api/auth/config");
}

export async function loginWithGoogle(credential) {
  return apiFetch("/api/auth/google", {
    method: "POST",
    body: JSON.stringify({ credential }),
  });
}

export async function fetchMe() {
  return apiFetch("/api/auth/me");
}

export async function getAdminOverview() {
  return apiFetch("/api/admin/overview");
}

export async function getAdminMarketSeries(quarters = 12) {
  const params = new URLSearchParams({ quarters: String(quarters) });
  return apiFetch(`/api/admin/market-series?${params}`);
}

export async function getAdminUsers({ query = "", activity = "enabled", page = 1, limit = 12 } = {}) {
  const params = new URLSearchParams({
    activity,
    page: String(page),
    limit: String(limit),
  });
  if (query.trim()) params.set("q", query.trim());
  return apiFetch(`/api/admin/users?${params}`);
}

export async function getAdminJobs({ query = "", status = "ALL", page = 1, limit = 12 } = {}) {
  const params = new URLSearchParams({ page: String(page), limit: String(limit) });
  if (query.trim()) params.set("q", query.trim());
  if (status !== "ALL") params.set("status", status);
  return apiFetch(`/api/admin/jobs?${params}`);
}

export async function updateAdminJobStatus(jobId, status) {
  return apiFetch(`/api/admin/jobs/${jobId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });
}

export async function getProfile() {
  return apiFetch("/api/profile");
}

export async function updateProfile(profile) {
  return apiFetch("/api/profile", {
    method: "PATCH",
    body: JSON.stringify(profile),
  });
}

export async function downloadCV(resumeId, filename) {
  const token = getAuthToken();
  const res = await fetch(`${API_BASE}/api/cv/${resumeId}/file`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) {
    if (res.status === 401) notifyUnauthorized();
    const body = await parseJSON(res).catch(() => ({}));
    throw new Error(body?.error?.message || `Download failed (${res.status})`);
  }
  const blobUrl = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = blobUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
}

// ---------------------------------------------------------------------------
// Job adapters — transform backend shape to frontend shape
// ---------------------------------------------------------------------------

function adaptJob(job) {
  const skillNames = [...(job.required_skills || []), ...(job.preferred_skills || [])];
  return {
    id: job.id,
    title: job.title,
    company: job.company || "Unknown",
    country: job.country || "Remote",
    city: job.city,
    remote: job.remote,
    work_mode: job.work_mode,
    employment_type: job.employment_type,
    skills: skillNames,
    skillNames,
    experienceMin: 1,
    experienceMax: 5,
    postedAt: job.posted_at,
    source: job.source,
    sourceUrl: job.source_url,
    status: job.status,
    description: job.description || null,
  };
}

function jobSkillNames(job) {
  return job.skillNames || job.skills || [];
}

function jobWithMatch(job, cvAnalysis) {
  const names = jobSkillNames(job);
  const match = cvAnalysis ? computeJobMatch(job, names, cvAnalysis) : null;
  const ats = cvAnalysis ? computeATSScore(job, cvAnalysis) : null;
  return { ...job, skillNames: names, match, ats };
}

// ---------------------------------------------------------------------------
// Skill-market helpers — derived from DB aggregates
// ---------------------------------------------------------------------------

function buildSkillStatsFromJobs(jobs) {
  const skillMap = new Map();
  for (const job of jobs) {
    const names = jobSkillNames(job);
    for (const name of names) {
      if (!skillMap.has(name)) {
        skillMap.set(name, { name, demand: 0, jobCount: 0, countries: new Set() });
      }
      const s = skillMap.get(name);
      s.demand += 1;
      s.jobCount += 1;
      if (job.country) s.countries.add(job.country);
    }
  }

  const totalJobs = jobs.length || 1;
  return [...skillMap.values()]
    .map((s) => ({
      skill: s.name,
      demand: Math.round((s.demand / totalJobs) * 100),
      growth: 0,
      jobs: s.jobCount,
      role: s.name,
      status: "Stable",
    }))
    .sort((a, b) => b.demand - a.demand);
}

// ---------------------------------------------------------------------------
// GET /api/dashboard
// ---------------------------------------------------------------------------

export async function getDashboard({ region = "All Africa", period = "Last 6 months" } = {}) {
  const params = new URLSearchParams();
  if (region && region !== "All Africa") params.set("country", region);
  const qs = params.toString();
  const data = await apiFetch(`/api/dashboard${qs ? `?${qs}` : ""}`);

  const trending = (data.market_insights?.top_skills || []).slice(0, 8).map((s) => ({
    skill: s.skill,
    value: s.count,
  }));

  const totalJobs = data.market_insights?.total_available_jobs || 1;
  const topSkill = trending[0] || { skill: "N/A", value: 0 };
  const remotePct = data.market_insights?.remote_pct ?? (
    data.available_jobs?.length
      ? Math.round((data.available_jobs.filter((j) => j.remote).length / data.available_jobs.length) * 100)
      : 0
  );

  return {
    filters: { region, period },
    snapshot: {
      mostDemandedSkill: { name: topSkill.skill, detail: `Requested in ${topSkill.value} postings` },
      fastestGrowingSkill: { name: topSkill.skill, growthRate: 0 },
      remotePct,
    },
    trendingSkills: trending,
    highlightSkillTrend: {
      skill: topSkill.skill,
      growthRate: 0,
      points: [],
    },
    dataSource: {
      source: "JobPulseKE + TechMap database",
      collectedAt: new Date().toISOString().split("T")[0],
      sampleSize: totalJobs,
    },
    weeklyActivity: {
      added: data.market_insights?.jobs_added_this_week ?? 0,
      removed: data.market_insights?.jobs_removed_this_week ?? 0,
    },
    topCountries: (data.market_insights?.top_countries || []).slice(0, 5),
    recentJobs: (data.available_jobs || []).map(adaptJob),
  };
}

// ---------------------------------------------------------------------------
// GET /api/skills
// ---------------------------------------------------------------------------

export async function getMarketSkills({ query = "", sortKey = "demand", country, industry } = {}) {
  const params = new URLSearchParams();
  if (country && country !== "All countries") params.set("country", country);
  params.set("limit", "100");

  const data = await apiFetch(`/api/jobs/skills/demand?${params}`);
  let rows = (data.skills || []).map((s) => ({
    skill: s.skill,
    demand: s.demand,
    growth: s.growth || 0,
    jobs: s.jobs,
    role: s.role || s.skill,
    status: s.status || "Stable",
  }));
  if (query.trim()) {
    const q = query.trim().toLowerCase();
    rows = rows.filter((r) => r.skill.toLowerCase().includes(q));
  }
  rows.sort((a, b) => b[sortKey] - a[sortKey]);

  return {
    skills: rows,
    total: rows.length,
    filters: { country, industry },
    dataSource: data.dataSource || { source: "JobPulseKE + TechMap database", collectedAt: new Date().toISOString().split("T")[0] },
  };
}

// ---------------------------------------------------------------------------
// GET /api/jobs (with optional CV-based matching)
// ---------------------------------------------------------------------------

export async function getRecommendedJobs({
  query = "",
  country,
  remoteOnly = false,
  sortBy = "match",
  cvAnalysis = null,
  desiredRoles = [],
} = {}) {
  const params = new URLSearchParams();
  if (query) params.set("q", query);
  if (country && country !== "All countries") params.set("country", country);
  if (remoteOnly) params.set("remote", "true");
  params.set("limit", "100");

  const data = await apiFetch(`/api/jobs?${params}`);
  let rows = (data.jobs || [])
    .map(adaptJob)
    .map((j) => jobWithMatch(j, cvAnalysis))
    .map((j) => ({ ...j, isTargetRole: jobMatchesAnyRole(j, desiredRoles) }));

  const sorters = {
    match: (a, b) => {
      const aHas = a.skillNames?.length > 0 ? 1 : 0;
      const bHas = b.skillNames?.length > 0 ? 1 : 0;
      if (aHas !== bHas) return bHas - aHas;
      return (b.match?.matchScore ?? -1) - (a.match?.matchScore ?? -1);
    },
    recent: (a, b) => new Date(b.postedAt || 0) - new Date(a.postedAt || 0),
    fewestGaps: (a, b) => (a.match?.missingSkills.length ?? 99) - (b.match?.missingSkills.length ?? 99),
  };
  rows.sort(sorters[sortBy] ?? sorters.match);

  const targetCount = desiredRoles.length ? rows.filter((j) => j.isTargetRole).length : 0;

  return {
    jobs: rows,
    total: rows.length,
    targetCount,
    personalized: !!cvAnalysis,
  };
}

export async function getJobs(params = {}) {
  return getRecommendedJobs({ ...params, cvAnalysis: null });
}

// ---------------------------------------------------------------------------
// CV upload, analysis, persistence, and resume helpers
// ---------------------------------------------------------------------------

async function buildCVAnalysis(analysis, filename, resumeId) {
  // Transform backend CV analysis to frontend shape
  const foundSkills = (analysis.skills || []).map((s) => s.name);

  // Get all jobs to compute missing skill priorities
  const jobData = await apiFetch("/api/jobs?limit=200");
  const allJobs = (jobData.jobs || []).map(adaptJob);

  // Build skill stats from jobs
  const skillStats = buildSkillStatsFromJobs(allJobs);

  const missingSkills = (analysis.missing_skills || []).slice(0, 8).map((name) => {
    const stats = skillStats.find((s) => s.skill.toLowerCase() === name.toLowerCase());
    const difficulty = (stats?.demand || 0) > 60 ? "Medium" : (stats?.demand || 0) > 35 ? "Medium" : "High";
    const { score, priority } = scoreSkillPriority({
      demand: stats?.demand || 50,
      growthRate: stats?.growth || 0,
      difficulty,
      roleRelevance: 70,
    });
    return {
      name,
      demand: stats?.demand || 50,
      postings: stats?.jobs || 0,
      difficulty,
      priority,
      priorityScore: score,
    };
  }).sort((a, b) => b.priorityScore - a.priorityScore);

  const overallMatch = analysis.cv_score || Math.round(
    (foundSkills.length / (foundSkills.length + missingSkills.length)) * 100
  );

  const SKILL_CATEGORIES = ["Programming", "Databases", "Cloud", "Data Analytics", "Machine Learning", "Visualization", "Soft Skills"];
  const radar = SKILL_CATEGORIES.map((category, i) => ({
    category,
    you: Math.min(100, 30 + (foundSkills.length * 8) + i * 5),
    market: 50 + i * 7,
  }));

  return {
    profile: {
      name: filename?.replace(/\.[^.]+$/, "") || "Candidate",
      currentRole: analysis.seniority_level || "Professional",
      yearsExperience: analysis.years_experience || 0,
      location: "Not provided",
    },
    foundSkills,
    missingSkills,
    radar,
    overallMatch,
    biggestOpportunity: missingSkills[0] || null,
    analyzedAt: analysis.created_at,
    nonTechDetected: analysis.non_tech_detected || foundSkills.length <= 2,
    // Pass through raw backend data for downstream use
    _raw: analysis,
    _resumeId: resumeId,
  };
}

async function waitForCVAnalysis(resumeId, onStageChange) {
  const stages = ["Analyzing skills", "Extracting metadata", "Computing match scores", "Generating recommendations"];
  let analysis = null;
  for (let attempt = 0; attempt < 30; attempt++) {
    onStageChange?.(stages[Math.min(attempt, stages.length - 1)]);
    const status = await apiFetch(`/api/cv/${resumeId}/status`);
    const stage = status.status?.toLowerCase();
    if (stage === "completed") {
      analysis = await apiFetch(`/api/cv/${resumeId}`);
      break;
    }
    if (stage === "failed") {
      throw new Error(status.error_message || "CV analysis failed");
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  if (!analysis) throw new Error("CV analysis timed out");
  return analysis;
}

export async function getLatestCVAnalysis() {
  const latest = await apiFetch("/api/cv/latest");
  if (!latest) return null;
  if (latest.status?.toLowerCase() === "failed") {
    throw new Error("Your saved CV analysis failed. Upload the document again to retry.");
  }
  const analysis = latest.analysis || await waitForCVAnalysis(latest.resume_id);
  return buildCVAnalysis(analysis, latest.original_filename, latest.resume_id);
}

export async function analyzeCV(file, onStageChange) {
  onStageChange?.("Uploading CV");
  const uploadRes = await apiFetch("/api/cv/upload", {
    method: "POST",
    body: (() => { const fd = new FormData(); fd.append("file", file); return fd; })(),
  });

  await apiFetch(`/api/cv/${uploadRes.resume_id}/analyze`, { method: "POST" });
  const analysis = await waitForCVAnalysis(uploadRes.resume_id, onStageChange);
  return buildCVAnalysis(analysis, file?.name, uploadRes.resume_id);
}

export async function matchJobDescription(file) {
  const formData = new FormData();
  formData.append("file", file);
  return apiFetch("/api/cv/match-job-description", {
    method: "POST",
    body: formData,
  });
}

// ---------------------------------------------------------------------------
// POST /api/jobs/:id/match
// ---------------------------------------------------------------------------

export async function matchJobToCV(job, cvAnalysis) {
  if (!cvAnalysis) return null;
  const names = jobSkillNames(job);
  return computeJobMatch(job, names, cvAnalysis);
}

// ---------------------------------------------------------------------------
// Opportunity unlocks (derived from jobs + CV analysis)
// ---------------------------------------------------------------------------

const QUALIFYING_THRESHOLD = 70;

export async function getOpportunityUnlocks(cvAnalysis) {
  if (!cvAnalysis) return { unlocks: [] };

  const jobData = await apiFetch("/api/jobs?limit=200");
  const jobs = (jobData.jobs || []).map(adaptJob);

  const unlocks = (cvAnalysis.missingSkills || []).map((missing) => {
    const hypotheticalCV = { ...cvAnalysis, foundSkills: [...cvAnalysis.foundSkills, missing.name] };
    let unlockedCount = 0;
    const unlockedJobIds = [];
    for (const job of jobs) {
      const names = jobSkillNames(job);
      if (!names.includes(missing.name)) continue;
      const before = computeJobMatch(job, names, cvAnalysis).matchScore;
      const after = computeJobMatch(job, names, hypotheticalCV).matchScore;
      if (before < QUALIFYING_THRESHOLD && after >= QUALIFYING_THRESHOLD) {
        unlockedCount += 1;
        unlockedJobIds.push(job.id);
      }
    }
    return { skill: missing.name, priority: missing.priority, unlockedCount, unlockedJobIds };
  })
    .filter((u) => u.unlockedCount > 0)
    .sort((a, b) => b.unlockedCount - a.unlockedCount);

  return { unlocks };
}

// ---------------------------------------------------------------------------
// Career paths (derived from job data)
// ---------------------------------------------------------------------------

export async function getCareerPaths(cvAnalysis) {
  if (!cvAnalysis) return { paths: [] };

  const jobData = await apiFetch("/api/jobs?limit=200");
  const jobs = (jobData.jobs || []).map(adaptJob);

  const roleToJobs = new Map();
  for (const job of jobs) {
    if (!roleToJobs.has(job.title)) roleToJobs.set(job.title, []);
    roleToJobs.get(job.title).push(job);
  }

  const foundSet = new Set(cvAnalysis.foundSkills);
  const paths = [...roleToJobs.entries()]
    .map(([role, jobsForRole]) => {
      const requiredSkillSet = new Set(jobsForRole.flatMap((j) => jobSkillNames(j)));
      const required = [...requiredSkillSet];
      const have = required.filter((s) => foundSet.has(s));
      const missing = required.filter((s) => !foundSet.has(s));
      const matchScore = required.length ? Math.round((have.length / required.length) * 100) : 0;
      return { role, matchScore, requiredSkills: required, matchingSkills: have, missingSkills: missing, jobCount: jobsForRole.length };
    })
    .sort((a, b) => b.matchScore - a.matchScore);

  return { paths };
}

// ---------------------------------------------------------------------------
// Career insights (analytics data + user profile)
// ---------------------------------------------------------------------------

export async function getCareerInsights() {
  return apiFetch("/api/career-insights");
}

// ---------------------------------------------------------------------------
// Sync skill insight lookup
// ---------------------------------------------------------------------------

export function getSkillInsight(skillName) {
  return { demand: 50, postings: 0, growthRate: 0, difficulty: "Medium", priority: "MEDIUM" };
}

// ---------------------------------------------------------------------------
// POST /api/rag/ask — AI assistant (RAG-powered)
// ---------------------------------------------------------------------------

export async function askRAG(question, topK = 5, history = []) {
  return apiFetch("/api/rag/ask", {
    method: "POST",
    body: JSON.stringify({ question, top_k: topK, history }),
  });
}

// ---------------------------------------------------------------------------
// POST /api/rag/ask-stream — streaming RAG (SSE)
// ---------------------------------------------------------------------------

export async function* askRAGStream(question, topK = 5, history = []) {
  const token = getAuthToken();
  const headers = { "Content-Type": "application/json" };
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}/api/rag/ask-stream`, {
    method: "POST",
    headers,
    body: JSON.stringify({ question, top_k: topK, history }),
  });

  if (!res.ok) {
    if (res.status === 401) notifyUnauthorized();
    const body = await parseJSON(res).catch(() => ({}));
    throw new Error(body?.error?.message || `Streaming failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop(); // Keep incomplete line in buffer

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed || !trimmed.startsWith("data: ")) continue;
      const payload = trimmed.slice(6);
      if (payload === "[DONE]") return;
      try {
        const event = JSON.parse(payload);
        yield event;
      } catch {
        // Ignore malformed SSE lines
      }
    }
  }
}

// ---------------------------------------------------------------------------
// GET /api/dashboard/skill-trend — time series for a skill
// ---------------------------------------------------------------------------

export async function getSkillTrend(skill, months = 12) {
  const params = new URLSearchParams({ skill, months: String(months) });
  const data = await apiFetch(`/api/dashboard/skill-trend?${params}`);
  return {
    skill: data.skill,
    growthRate: data.growth_rate,
    points: data.points || [],
  };
}

// ---------------------------------------------------------------------------
// GET /api/recommendations — courses + interview prep from backend
// ---------------------------------------------------------------------------

export async function getRecommendations() {
  try {
    const data = await apiFetch("/api/recommendations");
    return {
      courses: (data.courses || []).map((r) => ({
        title: r.title,
        skill: r.related_skill,
        provider: r.provider,
        url: r.url,
        reason: r.reason,
        priority: r.priority,
        duration: r.duration || "Self-paced",
        difficulty: r.difficulty || "All levels",
      })),
      interviewPrep: (data.interview_platforms || []).map((r) => ({
        title: r.title,
        skill: r.related_skill,
        provider: r.provider,
        url: r.url,
        reason: r.reason,
        duration: r.duration || "30 min",
        format: r.difficulty || "Mock interview",
      })),
    };
  } catch {
    return { courses: [], interviewPrep: [] };
  }
}
