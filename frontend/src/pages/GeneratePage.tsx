import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ApiError, generateSchedules, getMeta, validateDataset } from '../api';
import { Icon, type IconName } from '../components/Icons';
import MetricsGrid from '../components/MetricsGrid';
import PageHeader from '../components/PageHeader';
import { SkeletonBlock, SkeletonLine } from '../components/Skeleton';
import type { FeasibilityReport, GenerateResponse, MetaResponse, ScheduleMetrics } from '../types';

const gapLabel = (gaps: number) => (gaps === 0 ? 'perfect' : `${gaps} gap${gaps === 1 ? '' : 's'}`);

interface CompareRow {
  label: string;
  fmt: (m: ScheduleMetrics) => string;
  value: (m: ScheduleMetrics) => number;
  better: 'high' | 'low' | 'none';
}

const COMPARE_ROWS: CompareRow[] = [
  { label: 'Composite score', fmt: (m) => `${m.score}`, value: (m) => m.score, better: 'high' },
  {
    label: 'Room utilization',
    fmt: (m) => `${m.room_utilization_pct}%`,
    value: (m) => m.room_utilization_pct,
    better: 'high',
  },
  { label: 'Rooms used', fmt: (m) => `${m.rooms_used}`, value: (m) => m.rooms_used, better: 'none' },
  { label: 'Student gaps', fmt: (m) => `${m.student_gaps}`, value: (m) => m.student_gaps, better: 'low' },
  { label: 'Late periods (last 2)', fmt: (m) => `${m.late_periods}`, value: (m) => m.late_periods, better: 'low' },
  { label: 'Faculty gaps', fmt: (m) => `${m.faculty_gaps}`, value: (m) => m.faculty_gaps, better: 'low' },
  {
    label: 'Consecutive breaches',
    fmt: (m) => `${m.consecutive_breaches}`,
    value: (m) => m.consecutive_breaches,
    better: 'low',
  },
  {
    label: 'Faculty load spread',
    fmt: (m) => `${m.faculty_load_spread}`,
    value: (m) => m.faculty_load_spread,
    better: 'low',
  },
  { label: 'Teaching periods', fmt: (m) => `${m.teaching_periods}`, value: (m) => m.teaching_periods, better: 'none' },
];

const PROFILE_ICON: Record<string, IconName> = {
  balanced: 'target',
  'student-comfort': 'cap',
  utilization: 'barChart',
};

const PROFILE_TONE: Record<string, string> = {
  balanced: 'blue',
  'student-comfort': 'violet',
  utilization: 'green',
};

const SOLVE_STEPS = [
  { icon: 'database' as IconName, title: 'Warm start', text: 'Greedy placement seeds the solver.' },
  { icon: 'zap' as IconName, title: 'CP-SAT search', text: 'Hard constraints + soft objectives.' },
  { icon: 'shield' as IconName, title: 'Verify & save', text: 'Independent verifier checks every variant.' },
];

export default function GeneratePage() {
  const [meta, setMeta] = useState<MetaResponse | null>(null);
  const [timeLimit, setTimeLimit] = useState(2);
  const [loading, setLoading] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [errorIssues, setErrorIssues] = useState<string[]>([]);
  const [result, setResult] = useState<GenerateResponse | null>(null);
  const [report, setReport] = useState<FeasibilityReport | null>(null);

  useEffect(() => {
    getMeta().then(setMeta).catch(() => undefined);
    validateDataset().then(setReport).catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!loading) return;
    const started = Date.now();
    setElapsed(0);
    const timer = window.setInterval(() => setElapsed((Date.now() - started) / 1000), 200);
    return () => window.clearInterval(timer);
  }, [loading]);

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

  const estimate = useMemo(
    () => ({ lo: timeLimit * 3, hi: timeLimit * 3 + 2 }),
    [timeLimit],
  );

  const progressPct = Math.min(96, Math.round((elapsed / estimate.hi) * 100));

  return (
    <div className="stack">
      <PageHeader
        eyebrow="Generate"
        icon="sparkles"
        title="Build timetable variants"
        description="One click runs the CP-SAT engine with three objective profiles — balanced, student-comfort and utilization-focused — and saves every valid variant."
      />

      {report && !report.feasible && (
        <div className="alert alert-error">
          <div className="alert-title">
            <Icon name="alert" size={16} /> This dataset is not feasible.
          </div>
          Fix these issues before generating:
          <ul>
            {report.errors.map((e, i) => (
              <li key={i}>{e.message}</li>
            ))}
          </ul>
          <Link to="/data" className="btn btn-sm mt-8">
            <Icon name="database" size={14} /> Open dataset
          </Link>
        </div>
      )}

      <div className="gen-panel">
        <div className="gen-copy">
          <span className="gen-icon">
            <Icon name="zap" size={22} />
          </span>
          <div>
            <h2>Run KramaGrid solver</h2>
            <p>
              {report?.feasible ? (
                <>
                  Feasibility pre-check passed. Generating <b>3 variants</b> — each solved with
                  CP-SAT and checked by the independent verifier.
                </>
              ) : (
                'Run validation and generation on the seeded sample college.'
              )}
            </p>
          </div>
        </div>
        <div className="row gen-controls">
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
            className="btn btn-primary gen-btn"
            onClick={handleGenerate}
            disabled={loading || (report ? !report.feasible : false)}
          >
            {loading ? (
              <>
                <span className="spinner" /> Solving…
              </>
            ) : (
              <>
                <Icon name="play" size={15} /> Generate 3 variants
              </>
            )}
          </button>
        </div>
      </div>

      {loading && (
        <div className="card gen-running" role="status" aria-live="polite">
          <div className="gen-running-head">
            <div>
              <b>Solving three variants…</b>
              <span className="muted">
                {' '}
                {elapsed.toFixed(1)}s elapsed · usually {estimate.lo}–{estimate.hi}s
              </span>
            </div>
            <span className="badge badge-blue">
              <span className="pulse-dot" aria-hidden /> CP-SAT running
            </span>
          </div>
          <div className="progress-track mt-16">
            <span style={{ width: `${Math.max(6, progressPct)}%` }} />
          </div>
          <div className="gen-steps mt-16">
            {SOLVE_STEPS.map((s, i) => (
              <div className="gen-step" key={s.title}>
                <span className="gen-step-icon">
                  <Icon name={s.icon} size={16} />
                </span>
                <div>
                  <b>
                    {i + 1}. {s.title}
                  </b>
                  <span>{s.text}</span>
                </div>
              </div>
            ))}
          </div>
          <div className="grid cols-3 mt-16" aria-hidden>
            {[0, 1, 2].map((i) => (
              <div className="variant-card variant-skeleton" key={i}>
                <SkeletonLine width="52%" height={18} />
                <SkeletonLine width="82%" height={12} />
                <SkeletonBlock height={58} />
                <SkeletonLine width="46%" height={30} />
              </div>
            ))}
          </div>
        </div>
      )}

      {error && (
        <div className="alert alert-error">
          <div className="alert-title">
            <Icon name="alert" size={16} /> {error}
          </div>
          {errorIssues.length > 0 && (
            <ul>
              {errorIssues.map((m, i) => (
                <li key={i}>{m}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {result && !loading && (
        <>
          <div className="result-banner">
            <div className="row">
              <span className="badge badge-green">
                <Icon name="check" size={12} /> 0 verifier violations
              </span>
              <span className="badge badge-blue">
                <Icon name="layers" size={12} /> {result.variants.length} variants generated
              </span>
              <span className="muted result-note">
                All variants saved — open one to edit, verify, publish or export.
              </span>
            </div>
          </div>

          <div className="grid cols-3">
            {sortedVariants.map((v, index) => {
              const m = v.metrics;
              const isBest = v.id === bestId;
              return (
                <div className={`variant-card ${isBest ? 'selected' : ''}`} key={v.id}>
                  <div className="variant-top">
                    <div className="variant-title">
                      <span className={`variant-icon tone-${PROFILE_TONE[v.profile] ?? 'blue'}`}>
                        <Icon name={PROFILE_ICON[v.profile] ?? 'target'} size={18} />
                      </span>
                      <div>
                        <h3>{v.name}</h3>
                        <div className="faint mono">{v.id}</div>
                      </div>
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
                    <div className="variant-chips">
                      <span className={`chip ${m.student_gaps === 0 ? 'chip-green' : ''}`}>
                        {gapLabel(m.student_gaps)} gaps
                      </span>
                      <span className="chip">{m.late_periods} late</span>
                      <span className={`chip ${m.consecutive_breaches === 0 ? 'chip-green' : ''}`}>
                        {m.consecutive_breaches} breaches
                      </span>
                    </div>
                  )}
                  <div className="row variant-foot">
                    <Link to={`/schedule/${v.id}`} className="btn btn-primary btn-sm">
                      Open timetable <Icon name="arrowRight" size={15} />
                    </Link>
                    {isBest ? (
                      <span className="badge badge-green">
                        <Icon name="sparkles" size={12} /> Best score
                      </span>
                    ) : (
                      <span className="faint variant-rank">Rank #{index + 1}</span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          {sortedVariants.length > 1 && sortedVariants.every((v) => v.metrics) && (
            <div className="card">
              <div className="card-head">
                <div>
                  <h3>Compare variants</h3>
                  <p>Side-by-side on the metrics that matter most — best value per row is highlighted.</p>
                </div>
              </div>
              <div className="table-wrap mt-16">
                <table className="data compare-table">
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
                    {COMPARE_ROWS.map((row) => {
                      const values = sortedVariants.map((v) => row.value(v.metrics as ScheduleMetrics));
                      const best =
                        row.better === 'none' || sortedVariants.length < 2
                          ? null
                          : row.better === 'high'
                            ? Math.max(...values)
                            : Math.min(...values);
                      return (
                        <tr key={row.label}>
                          <td>{row.label}</td>
                          {sortedVariants.map((v, i) => {
                            const isBest = best !== null && values[i] === best;
                            return (
                              <td key={v.id} className={isBest ? 'cell-best' : ''}>
                                {row.fmt(v.metrics as ScheduleMetrics)}
                                {isBest && <Icon name="check" size={13} />}
                              </td>
                            );
                          })}
                        </tr>
                      );
                    })}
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
