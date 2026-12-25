import { useEffect, useState, type CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { listSchedules, validateDataset } from '../api';
import { Icon, type IconName } from '../components/Icons';
import MetricsGrid from '../components/MetricsGrid';
import { SkeletonLine, SkeletonStats } from '../components/Skeleton';
import StatCard from '../components/StatCard';
import { formatDate, profileTitle, statusInfo, weeklySessionCount } from '../helpers';
import { useDataset } from '../hooks';
import type { FeasibilityReport, ScheduleSummary } from '../types';

function DemandRow({
  label,
  used,
  total,
  icon,
}: {
  label: string;
  used: number;
  total: number;
  icon: IconName;
}) {
  const pct = total > 0 ? Math.round((used / total) * 100) : 0;
  const state = pct > 100 ? 'over' : pct >= 90 ? 'tight' : 'ok';
  return (
    <div className="demand-row">
      <div className="demand-top">
        <span className="demand-label">
          <span className="demand-icon">
            <Icon name={icon} size={14} />
          </span>
          {label}
        </span>
        <span className={`demand-value demand-${state}`}>
          <b>{used}</b>
          <span className="faint"> / {total} slots</span>
          <span className="demand-pct">{pct}%</span>
        </span>
      </div>
      <div className={`bar bar-${state}`}>
        <span style={{ width: `${Math.min(100, Math.max(2, pct))}%` }} />
      </div>
    </div>
  );
}

const PIPELINE: { icon: IconName; title: string; text: string }[] = [
  { icon: 'database', title: 'Input dataset', text: 'Faculty, rooms, subjects, batches, NEP elective baskets, fixed classes.' },
  { icon: 'shield', title: 'Feasibility check', text: 'Demand vs. capacity in plain English before solving.' },
  { icon: 'zap', title: 'CP-SAT solver', text: 'Hard constraints + soft objectives, warm-started with a greedy schedule.' },
  { icon: 'check', title: 'Independent verifier', text: 'Re-checks every clash, room fit, load limit and basket rule.' },
  { icon: 'download', title: 'Publish & export', text: 'Drag-and-drop edits, PDF-ready Excel sheets, mobile student view.' },
];

const QUICK_LINKS: { to: string; icon: IconName; title: string; text: string; tone: string }[] = [
  {
    to: '/generate',
    icon: 'sparkles',
    title: 'Generate variants',
    text: 'Run three CP-SAT profiles side by side and compare scores.',
    tone: 'violet',
  },
  {
    to: '/schedules',
    icon: 'calendar',
    title: 'Review schedules',
    text: 'Publish, edit, verify, roll back and export timetables.',
    tone: 'blue',
  },
  {
    to: '/data',
    icon: 'database',
    title: 'Inspect dataset',
    text: 'Check feasibility inputs and reset to the seeded college.',
    tone: 'green',
  },
  {
    to: '/student',
    icon: 'cap',
    title: 'Student view',
    text: 'Preview the mobile-friendly timetable students will see.',
    tone: 'amber',
  },
];

export default function DashboardPage() {
  const { dataset, error, loading } = useDataset();
  const [report, setReport] = useState<FeasibilityReport | null>(null);
  const [schedules, setSchedules] = useState<ScheduleSummary[] | null>(null);
  const [reportError, setReportError] = useState<string | null>(null);

  useEffect(() => {
    validateDataset()
      .then(setReport)
      .catch((e: unknown) => setReportError(e instanceof Error ? e.message : 'Validation failed'));
    listSchedules()
      .then((d) => setSchedules(d.schedules))
      .catch(() => setSchedules([]));
  }, []);

  const published = schedules?.find((s) => s.status === 'published');
  const latest = schedules?.[0];
  const featured = published ?? latest;

  const classroomDemand = Number((report?.demand as Record<string, unknown> | undefined)?.classroom_periods ?? 0);
  const labDemand = Number((report?.demand as Record<string, unknown> | undefined)?.lab_periods ?? 0);
  const classroomSlots = Number((report?.capacity as Record<string, unknown> | undefined)?.classroom_slots ?? 0);
  const labSlots = Number((report?.capacity as Record<string, unknown> | undefined)?.lab_slots ?? 0);

  const scoreValue = featured?.score ?? 0;

  return (
    <div className="stack">
      <section className="hero hero-grid">
        <div className="hero-copy">
          <span className="badge badge-blue">
            <Icon name="sparkles" size={13} /> SIH25028 / SIH25091 · NEP 2020 aligned
          </span>
          <h1>
            Smart timetables,
            <br />
            <span className="grad">computed — not argued.</span>
          </h1>
          <p>
            KramaGrid builds conflict-free college timetables with a CP-SAT constraint engine: NEP
            2020 elective baskets, labs by batch, faculty load limits and fixed classes — verified
            by an independent checker and published in minutes, not days.
          </p>
          <div className="row mt-16">
            <Link to="/generate" className="btn btn-primary">
              <Icon name="sparkles" size={16} /> Generate schedules
            </Link>
            <Link to="/schedules" className="btn">
              <Icon name="calendar" size={16} /> View schedules
            </Link>
            <Link to="/student" className="btn btn-ghost">
              <Icon name="cap" size={16} /> Student view
            </Link>
          </div>
          <ul className="hero-points">
            <li>
              <Icon name="check" size={14} /> Zero conflicts by construction
            </li>
            <li>
              <Icon name="check" size={14} /> Three objective profiles per run
            </li>
            <li>
              <Icon name="check" size={14} /> Versioned edits with rollback
            </li>
          </ul>
        </div>

        <aside className="hero-panel" aria-label="Current timetable snapshot">
          {schedules === null ? (
            <div className="live-card live-card-loading">
              <SkeletonLine width="38%" height={12} />
              <SkeletonLine width="78%" height={26} style={{ marginTop: 18 }} />
              <SkeletonLine width="56%" height={13} style={{ marginTop: 10 }} />
              <SkeletonLine width="100%" height={64} style={{ marginTop: 18 }} />
              <SkeletonLine width="44%" height={34} style={{ marginTop: 18 }} />
            </div>
          ) : featured ? (
            <div className="live-card">
              <div className="live-head">
                <span className="live-kicker">
                  <span className="pulse-dot" aria-hidden />
                  {published ? 'Published timetable' : 'Latest draft'}
                </span>
                <span className={`badge ${statusInfo(featured.status).cls}`}>
                  {statusInfo(featured.status).label}
                </span>
              </div>
              <div className="live-body">
                <div className="live-title">
                  <h3>{featured.name}</h3>
                  <div className="live-meta">
                    <Icon name="cap" size={13} /> {profileTitle(featured.profile)}
                    <span className="dot-sep">·</span>
                    {formatDate(featured.created_at)}
                  </div>
                </div>
                <div
                  className="score-ring"
                  style={{ '--score': String(Math.max(0, Math.min(100, scoreValue))) } as CSSProperties}
                  title="Composite score (0–100)"
                >
                  <div className="score-ring-inner">
                    <b>{featured.score ?? '—'}</b>
                    <span>score</span>
                  </div>
                </div>
              </div>
              {featured.metrics && (
                <div className="live-metrics">
                  <MetricsGrid metrics={featured.metrics} compact />
                </div>
              )}
              <div className="live-foot">
                <Link to={`/schedule/${featured.id}`} className="btn btn-primary btn-sm">
                  Open timetable <Icon name="arrowRight" size={15} />
                </Link>
                <Link to="/schedules" className="btn btn-ghost btn-sm">
                  All schedules
                </Link>
              </div>
            </div>
          ) : (
            <div className="live-card live-empty">
              <span className="live-empty-icon">
                <Icon name="calendar" size={24} />
              </span>
              <h3>No timetable yet</h3>
              <p>Run the solver on the sample college to see KramaGrid in action.</p>
              <Link to="/generate" className="btn btn-primary btn-sm mt-8">
                <Icon name="sparkles" size={15} /> Generate now
              </Link>
            </div>
          )}
        </aside>
      </section>

      {error && (
        <div className="alert alert-error">
          <Icon name="alert" size={16} /> {error}
        </div>
      )}

      {loading ? (
        <SkeletonStats count={5} />
      ) : (
        dataset && (
          <section className="grid cols-5">
            <StatCard
              icon="building"
              tone="blue"
              value={dataset.divisions.length}
              label="Divisions"
              hint={`across ${new Set(dataset.divisions.map((d) => d.department)).size} departments`}
            />
            <StatCard
              icon="users"
              tone="violet"
              value={dataset.faculty.length}
              label="Faculty"
              hint="with load limits & availability"
            />
            <StatCard
              icon="layers"
              tone="green"
              value={dataset.rooms.length}
              label="Rooms"
              hint={`${dataset.rooms.filter((r) => r.kind === 'classroom').length} classrooms · ${dataset.rooms.filter((r) => r.kind === 'lab').length} labs`}
            />
            <StatCard
              icon="book"
              tone="amber"
              value={weeklySessionCount(dataset)}
              label="Weekly sessions"
              hint={`${dataset.baskets.length} NEP elective baskets`}
            />
            <StatCard
              icon="clock"
              tone="slate"
              value={
                <>
                  {dataset.grid.days.length} <span className="stat-times">×</span>{' '}
                  {dataset.grid.periods_per_day}
                </>
              }
              label="Grid"
              hint="days × periods per week"
            />
          </section>
        )
      )}

      <section className="grid cols-2 dashboard-lower">
        <div className="card">
          <div className="card-head">
            <div>
              <h3>Feasibility pre-check</h3>
              <p>Demand vs. capacity is verified before any solver runs.</p>
            </div>
            {report ? (
              report.feasible ? (
                <span className="badge badge-green">
                  <Icon name="check" size={12} /> Feasible
                </span>
              ) : (
                <span className="badge badge-red">
                  <Icon name="alert" size={12} /> {report.errors.length} problem
                  {report.errors.length === 1 ? '' : 's'}
                </span>
              )
            ) : (
              <span className="badge">checking…</span>
            )}
          </div>
          {report ? (
            <>
              <div className="demand-list mt-16">
                <DemandRow
                  label="Classroom periods"
                  used={classroomDemand}
                  total={classroomSlots}
                  icon="book"
                />
                <DemandRow label="Lab periods" used={labDemand} total={labSlots} icon="zap" />
              </div>
              {report.errors.length > 0 && (
                <div className="alert alert-error mt-16">
                  <div className="alert-title">
                    <Icon name="alert" size={15} /> Blocking issues
                  </div>
                  <ul>
                    {report.errors.slice(0, 5).map((e, i) => (
                      <li key={i}>{e.message}</li>
                    ))}
                  </ul>
                </div>
              )}
              {report.warnings.length > 0 && (
                <div className="alert alert-warning mt-16">
                  <div className="alert-title">
                    <Icon name="alert" size={15} /> Warnings
                  </div>
                  <ul>
                    {report.warnings.slice(0, 5).map((w, i) => (
                      <li key={i}>{w.message}</li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          ) : reportError ? (
            <div className="alert alert-error mt-16">
              <Icon name="alert" size={16} /> {reportError}
            </div>
          ) : (
            <div className="mt-16">
              <SkeletonLine width="100%" height={58} />
              <SkeletonLine width="100%" height={58} style={{ marginTop: 12 }} />
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-head">
            <div>
              <h3>Quick actions</h3>
              <p>Jump straight to the next step of your workflow.</p>
            </div>
          </div>
          <div className="quick-list mt-16">
            {QUICK_LINKS.map((q) => (
              <Link to={q.to} className="quick-link" key={q.to}>
                <span className={`quick-icon tone-${q.tone}`}>
                  <Icon name={q.icon} size={18} />
                </span>
                <span className="quick-copy">
                  <b>{q.title}</b>
                  <span>{q.text}</span>
                </span>
                <Icon name="chevronRight" size={16} className="quick-chevron" />
              </Link>
            ))}
          </div>
        </div>
      </section>

      <section className="card">
        <div className="card-head">
          <div>
            <h3>How it works</h3>
            <p>One pipeline from dataset to publishable timetable.</p>
          </div>
        </div>
        <div className="pipeline mt-16">
          {PIPELINE.map((step, i) => (
            <div className="pipeline-step" key={step.title}>
              <div className="pipeline-top">
                <span className="pipeline-icon">
                  <Icon name={step.icon} size={17} />
                </span>
                <span className="step-n">0{i + 1}</span>
              </div>
              <b>{step.title}</b>
              <span>{step.text}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
