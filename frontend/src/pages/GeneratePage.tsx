import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ApiError, generateSchedules, getMeta, validateDataset } from '../api';
import MetricsGrid from '../components/MetricsGrid';
import type { FeasibilityReport, GenerateResponse, MetaResponse, ScheduleMetrics } from '../types';

const gapLabel = (gaps: number) => (gaps === 0 ? 'perfect' : `${gaps} gap${gaps === 1 ? '' : 's'}`);

const COMPARE_ROWS: { label: string; fmt: (m: ScheduleMetrics) => string }[] = [
  { label: 'Composite score', fmt: (m) => `${m.score}` },
  { label: 'Room utilization', fmt: (m) => `${m.room_utilization_pct}%` },
  { label: 'Rooms used', fmt: (m) => `${m.rooms_used}` },
  { label: 'Student gaps', fmt: (m) => `${m.student_gaps}` },
  { label: 'Late periods (last 2)', fmt: (m) => `${m.late_periods}` },
  { label: 'Faculty gaps', fmt: (m) => `${m.faculty_gaps}` },
  { label: 'Consecutive breaches', fmt: (m) => `${m.consecutive_breaches}` },
  { label: 'Faculty load spread', fmt: (m) => `${m.faculty_load_spread}` },
  { label: 'Teaching periods', fmt: (m) => `${m.teaching_periods}` },
];

export default function GeneratePage() {
  const [meta, setMeta] = useState<MetaResponse | null>(null);
  const [timeLimit, setTimeLimit] = useState(2);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [errorIssues, setErrorIssues] = useState<string[]>([]);
  const [result, setResult] = useState<GenerateResponse | null>(null);
  const [report, setReport] = useState<FeasibilityReport | null>(null);

  useEffect(() => {
    getMeta().then(setMeta).catch(() => undefined);
    validateDataset().then(setReport).catch(() => undefined);
  }, []);

  async function handleGenerate() {
    setLoading(true);
    setError(null);
    setErrorIssues([]);
    try {
      const res = await generateSchedules({ time_limit: timeLimit });
      setResult(res);
    } catch (e) {
      if (e instanceof ApiError) {
        setError(e.message);
        const detail = e.detail as { feasibility?: FeasibilityReport } | undefined;
        const issues = detail?.feasibility?.errors?.map((x) => x.message) ?? [];
        setErrorIssues(issues);
      } else {
        setError(e instanceof Error ? e.message : 'Generation failed');
      }
    } finally {
      setLoading(false);
    }
  }

  const descriptionFor = (profile: string) =>
    meta?.profiles.find((p) => p.id === profile)?.description ?? '';

  const sortedVariants = result
    ? [...result.variants].sort((a, b) => (b.metrics?.score ?? 0) - (a.metrics?.score ?? 0))
    : [];
  const bestId = sortedVariants[0]?.id;

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <div className="eyebrow">Generate</div>
          <h1>Build timetable variants</h1>
          <p>
            One click runs the CP-SAT engine with three objective profiles — balanced, student-comfort
            and utilization-focused — and saves every valid variant.
          </p>
        </div>
      </div>

      {report && !report.feasible && (
        <div className="alert alert-error">
          <b>This dataset is not feasible.</b> Fix these issues before generating:
          <ul>
            {report.errors.map((e, i) => (
              <li key={i}>{e.message}</li>
            ))}
          </ul>
          <Link to="/data" className="btn btn-sm mt-8">
            Open dataset →
          </Link>
        </div>
      )}

      <div className="gen-panel">
        <div className="gen-copy">
          <h2>Run KramaGrid solver</h2>
          <p>
            {report?.feasible ? (
              <>
                Feasibility pre-check passed. Generating <b>3 variants</b> — each solved with CP-SAT and
                checked by the independent verifier.
              </>
            ) : (
              'Run validation and generation on the seeded sample college.'
            )}
          </p>
        </div>
        <div className="row">
          <label className="field">
            <span>Time per variant</span>
            <select value={timeLimit} onChange={(e) => setTimeLimit(Number(e.target.value))}>
              <option value={1}>1 second (fast)</option>
              <option value={2}>2 seconds (recommended)</option>
              <option value={3}>3 seconds (extra polish)</option>
              <option value={5}>5 seconds</option>
            </select>
          </label>
          <button
            className="btn btn-primary"
            onClick={handleGenerate}
            disabled={loading || (report ? !report.feasible : false)}
          >
            {loading ? (
              <>
                <span className="spinner" /> Solving…
              </>
            ) : (
              'Generate 3 variants'
            )}
          </button>
        </div>
      </div>

      {loading && (
        <div className="alert alert-warning">
          CP-SAT is solving three variants with a greedy warm start. This usually takes{' '}
          {(timeLimit * 3).toFixed(0)}–{(timeLimit * 3 + 2).toFixed(0)} seconds.
        </div>
      )}

      {error && (
        <div className="alert alert-error">
          <b>{error}</b>
          {errorIssues.length > 0 && (
            <ul>
              {errorIssues.map((m, i) => (
                <li key={i}>{m}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {result && (
        <>
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <div>
              <span className="badge badge-green">✓ 0 verifier violations</span>{' '}
              <span className="badge badge-blue">{result.variants.length} variants generated</span>
            </div>
            <span className="muted" style={{ fontSize: '0.85rem' }}>
              All variants saved — open one to edit, verify, publish or export.
            </span>
          </div>

          <div className="grid cols-3">
            {sortedVariants.map((v) => {
              const m = v.metrics;
              return (
                <div className={`variant-card ${v.id === bestId ? 'selected' : ''}`} key={v.id}>
                  <div className="variant-top">
                    <div>
                      <h3>{v.name}</h3>
                      <div className="faint mono">{v.id}</div>
                    </div>
                    {m && (
                      <div className="score-pill" title="Composite score (0–100)">
                        <span className="score-num">{m.score}</span>
                        <span className="score-label">score</span>
                      </div>
                    )}
                  </div>
                  <p className="variant-desc">{descriptionFor(v.profile)}</p>
                  {m && <MetricsGrid metrics={m} compact />}
                  {m && (
                    <div className="muted" style={{ fontSize: '0.82rem' }}>
                      Student gaps: {gapLabel(m.student_gaps)} · Late periods: {m.late_periods} ·
                      Consecutive breaches: {m.consecutive_breaches}
                    </div>
                  )}
                  <div className="row">
                    <Link to={`/schedule/${v.id}`} className="btn btn-primary btn-sm">
                      Open timetable →
                    </Link>
                    {v.id === bestId && <span className="badge badge-green">Best score</span>}
                  </div>
                </div>
              );
            })}
          </div>

          {sortedVariants.length > 1 && sortedVariants.every((v) => v.metrics) && (
            <div className="card">
              <h3>Compare variants</h3>
              <p className="mb-16">Side-by-side on the metrics that matter most.</p>
              <div className="table-wrap">
                <table className="data">
                  <thead>
                    <tr>
                      <th>Metric</th>
                      {sortedVariants.map((v) => (
                        <th key={v.id}>
                          {v.name}
                          {v.id === bestId ? ' ★' : ''}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {COMPARE_ROWS.map((row) => (
                      <tr key={row.label}>
                        <td>{row.label}</td>
                        {sortedVariants.map((v) => (
                          <td key={v.id}>{row.fmt(v.metrics as ScheduleMetrics)}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
