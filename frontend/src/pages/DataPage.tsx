import { useCallback, useEffect, useState } from 'react';
import { getDataset, resetDataset, validateDataset } from '../api';
import { weeklySessionCount } from '../helpers';
import type { Dataset, FeasibilityReport } from '../types';

type TabId = 'divisions' | 'faculty' | 'rooms' | 'courses' | 'baskets' | 'fixed';

const TABS: { id: TabId; label: string }[] = [
  { id: 'divisions', label: 'Divisions' },
  { id: 'faculty', label: 'Faculty' },
  { id: 'rooms', label: 'Rooms' },
  { id: 'courses', label: 'Courses' },
  { id: 'baskets', label: 'Elective baskets' },
  { id: 'fixed', label: 'Fixed classes' },
];

export default function DataPage() {
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [report, setReport] = useState<FeasibilityReport | null>(null);
  const [tab, setTab] = useState<TabId>('divisions');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    Promise.all([getDataset(), validateDataset()])
      .then(([d, r]) => {
        setDataset(d);
        setReport(r);
        setError(null);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Failed to load dataset'));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleReset() {
    setBusy(true);
    setMessage(null);
    try {
      const r = await resetDataset();
      setDataset(r.dataset);
      setReport(r.feasibility);
      setMessage('Dataset reset to the seeded sample college.');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Reset failed');
    } finally {
      setBusy(false);
    }
  }

  if (error) return <div className="alert alert-error">{error}</div>;
  if (!dataset || !report) return <div className="alert">Loading dataset…</div>;

  const facultyName = (id: string | null) =>
    dataset.faculty.find((f) => f.id === id)?.name ?? id ?? '—';
  const roomName = (id: string | null) => dataset.rooms.find((r) => r.id === id)?.name ?? id ?? '—';

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <div className="eyebrow">Dataset</div>
          <h1>{dataset.college}</h1>
          <p>
            {dataset.semester} · {dataset.grid.days.length} teaching days × {dataset.grid.periods_per_day}{' '}
            periods · lunch after period {dataset.grid.lunch_after}
          </p>
        </div>
        <div className="row">
          <button className="btn" onClick={load} disabled={busy}>
            Re-validate
          </button>
          <button className="btn" onClick={handleReset} disabled={busy}>
            Reset to seed
          </button>
        </div>
      </div>

      {message && <div className="alert alert-success">{message}</div>}

      {report.feasible ? (
        <div className="alert alert-success">
          ✓ Feasibility pre-check passed — demand fits capacity and no fixed-class conflicts were found.
        </div>
      ) : (
        <div className="alert alert-error">
          <b>Feasibility problems ({report.errors.length}):</b>
          <ul>
            {report.errors.map((e, i) => (
              <li key={i}>{e.message}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid cols-4">
        <div className="stat-card">
          <div className="value">{dataset.divisions.length}</div>
          <div className="label">Divisions</div>
        </div>
        <div className="stat-card">
          <div className="value">{dataset.faculty.length}</div>
          <div className="label">Faculty</div>
        </div>
        <div className="stat-card">
          <div className="value">{dataset.rooms.length}</div>
          <div className="label">Rooms</div>
        </div>
        <div className="stat-card">
          <div className="value">{dataset.courses.length}</div>
          <div className="label">Courses</div>
        </div>
        <div className="stat-card">
          <div className="value">{dataset.baskets.length}</div>
          <div className="label">Elective baskets</div>
        </div>
        <div className="stat-card">
          <div className="value">{weeklySessionCount(dataset)}</div>
          <div className="label">Weekly sessions</div>
        </div>
        <div className="stat-card">
          <div className="value">
            {String((report.demand as Record<string, unknown>).classroom_periods ?? '—')}{' '}
            <span className="faint" style={{ fontSize: '0.85rem' }}>
              / {String((report.capacity as Record<string, unknown>).classroom_slots ?? '—')}
            </span>
          </div>
          <div className="label">Classroom demand / slots</div>
        </div>
        <div className="stat-card">
          <div className="value">
            {String((report.demand as Record<string, unknown>).lab_periods ?? '—')}{' '}
            <span className="faint" style={{ fontSize: '0.85rem' }}>
              / {String((report.capacity as Record<string, unknown>).lab_slots ?? '—')}
            </span>
          </div>
          <div className="label">Lab demand / slots</div>
        </div>
      </div>

      <div className="tabs">
        {TABS.map((t) => (
          <button
            key={t.id}
            className={`tab ${tab === t.id ? 'active' : ''}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="table-wrap">
        {tab === 'divisions' && (
          <table className="data">
            <thead>
              <tr>
                <th>ID</th><th>Name</th><th>Department</th><th>Year</th><th>Size</th><th>Batches</th>
              </tr>
            </thead>
            <tbody>
              {dataset.divisions.map((d) => (
                <tr key={d.id}>
                  <td className="mono">{d.id}</td>
                  <td>{d.name}</td>
                  <td>{d.department}</td>
                  <td>{d.year}</td>
                  <td>{d.size}</td>
                  <td className="muted">
                    {d.batches.map((b) => `${b.id}: ${b.size}`).join(' · ') || '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === 'faculty' && (
          <table className="data">
            <thead>
              <tr>
                <th>ID</th><th>Name</th><th>Department</th><th>Max / week</th><th>Max / day</th>
                <th>Unavailable</th><th>Tags</th>
              </tr>
            </thead>
            <tbody>
              {dataset.faculty.map((f) => (
                <tr key={f.id}>
                  <td className="mono">{f.id}</td>
                  <td>{f.name}</td>
                  <td>{f.department}</td>
                  <td>{f.max_per_week}</td>
                  <td>{f.max_per_day}</td>
                  <td className="muted">
                    {f.unavailable.length
                      ? f.unavailable.map((u) => `${u.day} P${u.period}`).join(', ')
                      : '—'}
                  </td>
                  <td className="muted">{f.tags.join(', ') || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === 'rooms' && (
          <table className="data">
            <thead>
              <tr><th>ID</th><th>Name</th><th>Kind</th><th>Capacity</th><th>Tags</th></tr>
            </thead>
            <tbody>
              {dataset.rooms.map((r) => (
                <tr key={r.id}>
                  <td className="mono">{r.id}</td>
                  <td>{r.name}</td>
                  <td>
                    <span className={`badge ${r.kind === 'lab' ? 'badge-green' : 'badge-blue'}`}>
                      {r.kind}
                    </span>
                  </td>
                  <td>{r.capacity}</td>
                  <td className="muted">{r.tags.join(', ') || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === 'courses' && (
          <table className="data">
            <thead>
              <tr>
                <th>ID</th><th>Subject</th><th>Division</th><th>Faculty</th><th>Kind</th>
                <th>Duration</th><th>Sessions / wk</th><th>Batch</th><th>Room</th>
              </tr>
            </thead>
            <tbody>
              {dataset.courses.map((c) => (
                <tr key={c.id}>
                  <td className="mono">{c.id}</td>
                  <td>{c.subject}</td>
                  <td>{c.division_id}</td>
                  <td>{facultyName(c.faculty_id)}</td>
                  <td>
                    <span className={`badge ${c.kind === 'lab' ? 'badge-green' : 'badge-blue'}`}>
                      {c.kind}
                    </span>
                  </td>
                  <td>{c.duration}</td>
                  <td>{c.sessions_per_week}</td>
                  <td>{c.batch ?? '—'}</td>
                  <td className="muted">
                    {c.room_kind}
                    {c.room_tag ? ` · ${c.room_tag}` : ''}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === 'baskets' && (
          <table className="data">
            <thead>
              <tr><th>ID</th><th>Name</th><th>Type</th><th>Sessions / wk</th><th>Options (run together)</th></tr>
            </thead>
            <tbody>
              {dataset.baskets.map((b) => (
                <tr key={b.id}>
                  <td className="mono">{b.id}</td>
                  <td>{b.name}</td>
                  <td><span className="badge badge-amber">{b.kind}</span></td>
                  <td>{b.sessions_per_week}</td>
                  <td>
                    {b.options.map((o) => (
                      <div key={o.id}>
                        <b>{o.subject}</b>{' '}
                        <span className="muted">— {facultyName(o.faculty_id)} · {o.room_kind}</span>
                      </div>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {tab === 'fixed' && (
          <table className="data">
            <thead>
              <tr><th>ID</th><th>Title</th><th>Division</th><th>Faculty</th><th>Day</th><th>Period</th><th>Duration</th><th>Room</th></tr>
            </thead>
            <tbody>
              {dataset.fixed_classes.map((fx) => (
                <tr key={fx.id}>
                  <td className="mono">{fx.id}</td>
                  <td>{fx.title}</td>
                  <td>{fx.division_id ?? '—'}</td>
                  <td>{facultyName(fx.faculty_id)}</td>
                  <td>{fx.day}</td>
                  <td>{fx.period}</td>
                  <td>{fx.duration}</td>
                  <td>{roomName(fx.room_id)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
