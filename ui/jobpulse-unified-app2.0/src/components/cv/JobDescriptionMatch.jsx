import React, { useState } from "react";
import { CheckCircle2, FileText, Loader2, UploadCloud, XCircle } from "lucide-react";
import { matchJobDescription } from "../../api/client";
import { COLORS, FONTS } from "../../lib/theme";

const MAX_FILE_SIZE = 10 * 1024 * 1024;
const ACCEPTED_EXTENSIONS = [".pdf", ".docx", ".txt"];

function validateFile(file) {
  const extension = `.${file.name.split(".").pop().toLowerCase()}`;
  if (!ACCEPTED_EXTENSIONS.includes(extension)) {
    return "Upload a PDF, DOCX, or TXT job description.";
  }
  if (file.size === 0) return "This file is empty.";
  if (file.size > MAX_FILE_SIZE) return "The file must be 10MB or smaller.";
  return null;
}

export default function JobDescriptionMatch({ resumeId }) {
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const selectFile = (selectedFile) => {
    setResult(null);
    setError("");
    if (!selectedFile) {
      setFile(null);
      return;
    }
    const validationError = validateFile(selectedFile);
    setError(validationError || "");
    setFile(validationError ? null : selectedFile);
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!file || loading) return;
    setError("");
    setLoading(true);
    try {
      setResult(await matchJobDescription(file));
    } catch (matchError) {
      setError(matchError.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <section
      className="mb-6 rounded-2xl border bg-white p-5 sm:p-6"
      style={{ borderColor: COLORS.border }}
      aria-labelledby="job-description-match-title"
    >
      <div className="flex items-start gap-3">
        <div
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl"
          style={{ background: "rgba(250,81,15,0.08)", color: COLORS.accent }}
        >
          <UploadCloud size={19} />
        </div>
        <div>
          <h2
            id="job-description-match-title"
            className="text-base font-semibold"
            style={{ color: COLORS.textDark, fontFamily: FONTS.display }}
          >
            Match a job description
          </h2>
          <p className="mt-1 text-sm" style={{ color: COLORS.textSecondary }}>
            Upload a role description to compare its required skills with your analyzed CV.
          </p>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center">
        <label
          className="flex min-h-11 flex-1 cursor-pointer items-center gap-2 rounded-xl border px-3 py-2 text-sm"
          style={{ borderColor: COLORS.border, color: COLORS.textSecondary }}
        >
          <FileText size={16} style={{ color: COLORS.accent }} />
          <span className="min-w-0 flex-1 truncate">
            {file?.name || "Choose a PDF, DOCX, or TXT file"}
          </span>
          <input
            type="file"
            accept=".pdf,.docx,.txt"
            className="sr-only"
            onChange={(event) => selectFile(event.target.files?.[0])}
          />
        </label>
        <button
          type="submit"
          disabled={!file || loading}
          className="inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-5 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50"
          style={{ background: "linear-gradient(135deg, #FA510F, #E04500)" }}
        >
          {loading ? <Loader2 size={16} className="animate-spin" /> : <UploadCloud size={16} />}
          {loading ? "Checking match..." : "Check my match"}
        </button>
      </form>

      <p className="mt-2 text-xs" style={{ color: COLORS.textMuted }}>
        Maximum 10MB. The job description is analyzed for this match and is not saved.
      </p>

      {error && (
        <p role="alert" className="mt-3 text-sm" style={{ color: COLORS.error }}>
          {error}
        </p>
      )}

      {result && (
        <div className="mt-5 border-t pt-5" style={{ borderColor: COLORS.border }}>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <p className="text-sm font-semibold" style={{ color: COLORS.textDark }}>
                Skills match for {result.file_name}
              </p>
              <p className="mt-1 text-xs" style={{ color: COLORS.textSecondary }}>
                {result.matched_skills.length} of {result.required_skills.length} detected skills match your CV
              </p>
            </div>
            <p className="text-3xl font-bold" style={{ color: COLORS.accent, fontFamily: FONTS.display }}>
              {result.match_score}%
            </p>
          </div>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide" style={{ color: COLORS.success }}>
                Matched skills
              </h3>
              {result.matched_skills.length ? (
                <ul className="flex flex-wrap gap-2">
                  {result.matched_skills.map((skill) => (
                    <li
                      key={skill}
                      className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs"
                      style={{ background: "rgba(16,185,129,0.1)", color: COLORS.success }}
                    >
                      <CheckCircle2 size={12} /> {skill}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm" style={{ color: COLORS.textMuted }}>No matching skills detected.</p>
              )}
            </div>
            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide" style={{ color: COLORS.error }}>
                Skills to build
              </h3>
              {result.missing_skills.length ? (
                <ul className="flex flex-wrap gap-2">
                  {result.missing_skills.map((skill) => (
                    <li
                      key={skill}
                      className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs"
                      style={{ background: "rgba(239,68,68,0.08)", color: COLORS.error }}
                    >
                      <XCircle size={12} /> {skill}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm" style={{ color: COLORS.textMuted }}>No detected skill gaps.</p>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
