import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { listSchedules, validateDataset } from '../api';
import MetricsGrid from '../components/MetricsGrid';
import { formatDate, profileTitle, statusInfo, weeklySessionCount } from '../helpers';
import { useDataset } from '../hooks';
import type { FeasibilityReport, ScheduleSummary } from '../types';

export default function DashboardPage() {
  const { dataset, error, loading } = useDataset();
  const [report, setReport] = useState<FeasibilityReport | null>(null);
  const [schedules, setSchedules] = useState<ScheduleSummary[]>([]);
  const [reportError, setReportError] = useState<string | null>(null);

  useEffect(() => {
    validateDataset()
      .then(setReport)
      .catch((e: unknown) => setReportError(e instanceof Error ? e.message : 'Validation failed'));
    listSchedules()
      .then((d) => setSchedules(d.schedules))
      .catch(() => setSchedules([]));
  }, []);

  const published = schedules.find((s) => s.status === 'published');
  const latest = schedules[0];

  const classroomDemand = Number((report?.demand as Record<string, unknown> | undefined)?.classroom_periods ?? 0);
  const labDemand = Number((report?.demand as Record<string, unknown> | undefined)?.lab_periods ?? 0);
  const classroomSlots = Number((report?.capacity as Record<string, unknown> | undefined)?.classroom_slots ?? 0);
  const labSlots = Number((report?.capacity as Record<string, unknown> | undefined)?.lab_slots ?? 0);

  return (
    <div className="stack">
      <section className="hero">
        <span className="badge badge-blue">SIH25028 / SIH25091 · NEP 2020 aligned</span>
        <h1>
          Smart timetables,
          <br />
          <span className="grad">computed — not argued.</span>
        </h1>
        <p>
          KramaGrid builds conflict-free college timetables with a CP-SAT constraint engine: NEP 2020
          elective baskets, labs by batch, faculty load limits and fixed classes — verified by an
          independent checker and published in minutes, not days.
        </p>
        <div className="row mt-16">
          <Link to="/generate" className="btn btn-primary">
            Generate schedules
          </Link>
          <Link to="/schedules" className="btn">
            View schedules
          </Link>
          <Link to="/student" className="btn btn-ghost">
            Student view
          </Link>
        </div>
      </section>

      {error && <div className="alert alert-error">{error}</div>}

      {dataset && (
        <section className="grid cols-4">
          <div className="stat-card">
            <div className="value">{dataset.divisions.length}</div>
            <div className="label">Divisions</div>
            <div className="hint">across {new Set(dataset.divisions.map((d) => d.department)).size} departments</div>
          </div>
          <div className="stat-card">
            <div className="value">{dataset.faculty.length}</div>
            <div className="label">Faculty</div>
            <div className="hint">with load limits & availability</div>
          </div>
          <div className="stat-card">
            <div className="value">{dataset.rooms.length}</div>
            <div className="label">Rooms</div>
            <div className="hint">
              {dataset.rooms.filter((r) => r.kind === 'classroom').length} classrooms ·{' '}
              {dataset.rooms.filter((r) => r.kind === 'lab').length} labs
            </div>
          </div>
          <div className="stat-card">
            <div className="value">{weeklySessionCount(dataset)}</div>
            <div className="label">Weekly sessions</div>
            <div className="hint">{dataset.baskets.length} NEP elective baskets</div>
          </div>
          <div className="stat-card">
            <div className="value">{dataset.grid.days.length} × {dataset.grid.periods_per_day}</div>
            <div className="label">Grid</div>
            <div className="hint">days × periods per week</div>
          </div>
        </section>
      )}

      <section className="grid cols-2">
        <div className="card">
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <h3>Feasibility pre-check</h3>
            {report ? (
              report.feasible ? (
                <span className="badge badge-green">✓ Feasible</span>
              ) : (
                <span className="badge badge-red">✕ {report.errors.length} problem(s)</span>
              )
            ) : (
              <span className="badge">checking…</span>
            )}
          </div>
          <p>Demand vs. capacity is verified before any solver runs.</p>
          {report && (
            <>
              <div className="metrics-grid mt-16">
                <div className="metric">
                  <div className="metric-value">
                    {classroomDemand} <span className="faint" style={{ fontSize: '0.8rem' }}>/ {classroomSlots}</span>
                  </div>
                  <div className="metric-label">Classroom periods / slots</div>
                </div>
                <div className="metric">
                  <div className="metric-value">
                    {labDemand} <span className="faint" style={{ fontSize: '0.8rem' }}>/ {labSlots}</span>
                  </div>
                  <div className="metric-label">Lab periods / slots</div>
                </div>
              </div>
              {report.errors.length > 0 && (
                <div className="alert alert-error mt-16">
                  <ul>
                    {report.errors.slice(0, 5).map((e, i) => (
                      <li key={i}>{e.message}</li>
                    ))}
                  </ul>
                </div>
              )}
              {report.warnings.length > 0 && (
                <div className="alert alert-warning mt-16">
                  <ul>
                    {report.warnings.slice(0, 5).map((w, i) => (
                      <li key={i}>{w.message}</li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
          {reportError && <div className="alert alert-error mt-16">{reportError}</div>}
        </div>

        <div className="card">
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <h3>{published ? 'Published timetable' : 'Latest schedule'}</h3>
            {(published ?? latest) && (
              <span className={`badge ${statusInfo((published ?? latest)!.status).cls}`}>
                {statusInfo((published ?? latest)!.status).label}
              </span>
            )}
          </div>
          {published || latest ? (
            (() => {
              const s = (published ?? latest)!;
              return (
                <>
                  <p>
                    {s.name} · {profileTitle(s.profile)} · {formatDate(s.created_at)}
                  </p>
                  {s.metrics && <div className="mt-16">{<MetricsGrid metrics={s.metrics} compact />}</div>}
                  <div className="row mt-16">
                    <Link to={`/schedule/${s.id}`} className="btn btn-primary btn-sm">
                      Open timetable →
                    </Link>
                    <Link to="/schedules" className="btn btn-sm">
                      All schedules
                    </Link>
                  </div>
                </>
              );
            })()
          ) : (
            <>
              <p>No timetable generated yet. Run the solver on the sample college to see KramaGrid in action.</p>
              <div className="row mt-16">
                <Link to="/generate" className="btn btn-primary btn-sm">
                  Generate now →
                </Link>
              </div>
            </>
          )}
        </div>
      </section>

      <section className="card">
        <h3>How it works</h3>
        <p className="mb-16">One pipeline from dataset to publishable timetable.</p>
        <div className="pipeline">
          <div className="pipeline-step">
            <div className="step-n">01</div>
            <b>Input dataset</b>
            <span>Faculty, rooms, subjects, batches, NEP elective baskets, fixed classes.</span>
          </div>
          <div className="pipeline-step">
            <div className="step-n">02</div>
            <b>Feasibility check</b>
            <span>Demand vs. capacity in plain English before solving.</span>
          </div>
          <div className="pipeline-step">
            <div className="step-n">03</div>
            <b>CP-SAT solver</b>
            <span>Hard constraints + soft objectives, warm-started with a greedy schedule.</span>
          </div>
          <div className="pipeline-step">
            <div className="step-n">04</div>
            <b>Independent verifier</b>
            <span>Re-checks every clash, room fit, load limit and basket rule.</span>
          </div>
          <div className="pipeline-step">
            <div className="step-n">05</div>
            <b>Publish & export</b>
            <span>Drag-and-drop edits, PDF-ready Excel sheets, mobile student view.</span>
          </div>
        </div>
      </section>
    </div>
  );
}
