import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { getDataset, resetDataset, validateDataset } from '../api';
import ConfirmDialog from '../components/ConfirmDialog';
import { Icon } from '../components/Icons';
import PageHeader from '../components/PageHeader';
import { SkeletonLine, SkeletonStats } from '../components/Skeleton';
import StatCard from '../components/StatCard';
import { useToast } from '../components/Toast';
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

const SEARCH_HINTS: Record<TabId, string> = {
  divisions: 'Search divisions, departments or batches…',
  faculty: 'Search faculty, departments or tags…',
  rooms: 'Search rooms, kinds or tags…',
  courses: 'Search subjects, divisions, faculty or rooms…',
  baskets: 'Search baskets or elective options…',
  fixed: 'Search fixed classes, faculty or rooms…',
};

export default function DataPage() {
  const { notify } = useToast();
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [report, setReport] = useState<FeasibilityReport | null>(null);
  const [tab, setTab] = useState<TabId>('divisions');
  const [query, setQuery] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirmResetOpen, setConfirmResetOpen] = useState(false);
  const [revalidating, setRevalidating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [d, r] = await Promise.all([getDataset(), validateDataset()]);
      setDataset(d);
      setReport(r);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load dataset');
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleRevalidate() {
    setRevalidating(true);
    try {
      const r = await validateDataset();
      setReport(r);
      notify(
        r.feasible ? 'Feasibility pre-check passed — dataset is feasible.' : `Found ${r.errors.length} feasibility problem(s).`,
        r.feasible ? 'success' : 'warning',
      );
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Validation failed', 'error');
    } finally {
      setRevalidating(false);
    }
  }

  async function handleReset() {
    if (busy) return;
    setBusy(true);
    try {
      const r = await resetDataset();
      setDataset(r.dataset);
      setReport(r.feasibility);
      notify('Dataset reset to the seeded sample college.', 'success');
      setConfirmResetOpen(false);
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Reset failed', 'error');
    } finally {
      setBusy(false);
    }
  }

  if (error) {
    return (
      <div className="alert alert-error">
        <div className="alert-title">
          <Icon name="alert" size={16} /> {error}
        </div>
      </div>
    );
  }

  if (!dataset || !report) {
    return (
      <div className="stack">
        <PageHeader eyebrow="Dataset" icon="database" title="Loading dataset…" />
        <SkeletonStats count={8} />
        <div className="card">
          <SkeletonLine width={220} height={14} />
          <SkeletonLine width="100%" height={320} style={{ marginTop: 16 }} />
        </div>
      </div>
    );
  }

  const facultyName = (id: string | null) =>
    dataset.faculty.find((f) => f.id === id)?.name ?? id ?? '—';
  const roomName = (id: string | null) => dataset.rooms.find((r) => r.id === id)?.name ?? id ?? '—';

  const q = query.trim().toLowerCase();
  const hit = (...parts: (string | number | null | undefined)[]) =>
    !q || parts.join(' ').toLowerCase().includes(q);

  const demand = report.demand as Record<string, unknown>;
  const capacity = report.capacity as Record<string, unknown>;

  const divisions = dataset.divisions.filter((d) =>
    hit(d.id, d.name, d.department, d.year, d.batches.map((b) => b.id).join(' ')),
  );
  const faculty = dataset.faculty.filter((f) =>
    hit(f.id, f.name, f.department, f.tags.join(' ')),
  );
  const rooms = dataset.rooms.filter((r) => hit(r.id, r.name, r.kind, r.tags.join(' ')));
  const courses = dataset.courses.filter((c) =>
    hit(
      c.id,
      c.subject,
      c.division_id,
      facultyName(c.faculty_id),
      c.kind,
      c.batch,
      c.room_kind,
      c.room_tag,
    ),
  );
  const baskets = dataset.baskets.filter((b) =>
    hit(
      b.id,
      b.name,
      b.kind,
      b.options.map((o) => `${o.subject} ${facultyName(o.faculty_id)} ${o.room_kind}`).join(' '),
    ),
  );
  const fixed = dataset.fixed_classes.filter((fx) =>
    hit(fx.id, fx.title, fx.division_id, facultyName(fx.faculty_id), fx.day, roomName(fx.room_id)),
  );

  const tabCounts: Record<TabId, number> = {
    divisions: dataset.divisions.length,
    faculty: dataset.faculty.length,
    rooms: dataset.rooms.length,
    courses: dataset.courses.length,
    baskets: dataset.baskets.length,
    fixed: dataset.fixed_classes.length,
  };

  const emptyRow = (colSpan: number) => (
    <tr>
      <td colSpan={colSpan} className="table-empty">
        <Icon name="search" size={20} />
        <span>No rows match “{query}”.</span>
        <button type="button" className="btn btn-sm" onClick={() => setQuery('')}>
          Clear search
        </button>
      </td>
    </tr>
  );

  const tables: Record<TabId, { colSpan: number; body: ReactNode }> = {
    divisions: {
      colSpan: 6,
      body: divisions.length ? (
        divisions.map((d) => (
          <tr key={d.id}>
            <td className="mono">{d.id}</td>
            <td>
              <b>{d.name}</b>
            </td>
            <td>{d.department}</td>
            <td>{d.year}</td>
            <td>{d.size}</td>
            <td>
              <span className="metric-chips">
                {d.batches.length ? (
                  d.batches.map((b) => (
                    <span className="chip" key={b.id}>
                      {b.id}: {b.size}
                    </span>
                  ))
                ) : (
                  <span className="muted">—</span>
                )}
              </span>
            </td>
          </tr>
        ))
      ) : (
        emptyRow(6)
      ),
    },
    faculty: {
      colSpan: 7,
      body: faculty.length ? (
        faculty.map((f) => (
          <tr key={f.id}>
            <td className="mono">{f.id}</td>
            <td>
              <b>{f.name}</b>
            </td>
            <td>{f.department}</td>
            <td>{f.max_per_week}</td>
            <td>{f.max_per_day}</td>
            <td>
              {f.unavailable.length ? (
                <span className="metric-chips">
                  {f.unavailable.map((u) => (
                    <span className="chip chip-amber" key={`${u.day}-${u.period}`}>
                      {u.day} P{u.period}
                    </span>
                  ))}
                </span>
              ) : (
                <span className="muted">—</span>
              )}
            </td>
            <td>
              {f.tags.length ? (
                <span className="metric-chips">
                  {f.tags.map((t) => (
                    <span className="chip" key={t}>
                      {t}
                    </span>
                  ))}
                </span>
              ) : (
                <span className="muted">—</span>
              )}
            </td>
          </tr>
        ))
      ) : (
        emptyRow(7)
      ),
    },
    rooms: {
      colSpan: 5,
      body: rooms.length ? (
        rooms.map((r) => (
          <tr key={r.id}>
            <td className="mono">{r.id}</td>
            <td>
              <b>{r.name}</b>
            </td>
            <td>
              <span className={`badge ${r.kind === 'lab' ? 'badge-green' : 'badge-blue'}`}>
                {r.kind}
              </span>
            </td>
            <td>{r.capacity}</td>
            <td>
              {r.tags.length ? (
                <span className="metric-chips">
                  {r.tags.map((t) => (
                    <span className="chip" key={t}>
                      {t}
                    </span>
                  ))}
                </span>
              ) : (
                <span className="muted">—</span>
              )}
            </td>
          </tr>
        ))
      ) : (
        emptyRow(5)
      ),
    },
    courses: {
      colSpan: 9,
      body: courses.length ? (
        courses.map((c) => (
          <tr key={c.id}>
            <td className="mono">{c.id}</td>
            <td>
              <b>{c.subject}</b>
            </td>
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
        ))
      ) : (
        emptyRow(9)
      ),
    },
    baskets: {
      colSpan: 5,
      body: baskets.length ? (
        baskets.map((b) => (
          <tr key={b.id}>
            <td className="mono">{b.id}</td>
            <td>
              <b>{b.name}</b>
            </td>
            <td>
              <span className="badge badge-amber">{b.kind}</span>
            </td>
            <td>{b.sessions_per_week}</td>
            <td>
              <div className="stack-sm">
                {b.options.map((o) => (
                  <div key={o.id}>
                    <b>{o.subject}</b>{' '}
                    <span className="muted">
                      — {facultyName(o.faculty_id)} · {o.room_kind}
                    </span>
                  </div>
                ))}
              </div>
            </td>
          </tr>
        ))
      ) : (
        emptyRow(5)
      ),
    },
    fixed: {
      colSpan: 8,
      body: fixed.length ? (
        fixed.map((fx) => (
          <tr key={fx.id}>
            <td className="mono">{fx.id}</td>
            <td>
              <b>{fx.title}</b>
            </td>
            <td>{fx.division_id ?? '—'}</td>
            <td>{facultyName(fx.faculty_id)}</td>
            <td>{fx.day}</td>
            <td>{fx.period}</td>
            <td>{fx.duration}</td>
            <td>{roomName(fx.room_id)}</td>
          </tr>
        ))
      ) : (
        emptyRow(8)
      ),
    },
  };

  return (
    <div className="stack">
      <PageHeader
        eyebrow="Dataset"
        icon="database"
        title={dataset.college}
        description={
          <>
            {dataset.semester} · {dataset.grid.days.length} teaching days ×{' '}
            {dataset.grid.periods_per_day} periods · lunch after period {dataset.grid.lunch_after}
          </>
        }
        actions={
          <>
            <button className="btn" onClick={handleRevalidate} disabled={revalidating || busy}>
              <Icon name="refresh" size={15} /> {revalidating ? 'Validating…' : 'Re-validate'}
            </button>
            <button
              className="btn"
              onClick={() => setConfirmResetOpen(true)}
              disabled={busy || revalidating}
            >
              <Icon name="history" size={15} /> Reset to seed
            </button>
          </>
        }
      />

      {report.feasible ? (
        <div className="alert alert-success alert-inline">
          <Icon name="shield" size={17} />
          <span>
            <b>Feasibility pre-check passed</b> — demand fits capacity and no fixed-class conflicts
            were found.
          </span>
        </div>
      ) : (
        <div className="alert alert-error">
          <div className="alert-title">
            <Icon name="alert" size={16} /> Feasibility problems ({report.errors.length})
          </div>
          <ul>
            {report.errors.map((e, i) => (
              <li key={i}>{e.message}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid cols-4">
        <StatCard
          icon="building"
          tone="blue"
          value={dataset.divisions.length}
          label="Divisions"
          hint={`${new Set(dataset.divisions.map((d) => d.department)).size} departments`}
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
        <StatCard icon="book" tone="amber" value={dataset.courses.length} label="Courses" hint="core & lab courses" />
        <StatCard
          icon="sparkles"
          tone="violet"
          value={dataset.baskets.length}
          label="Elective baskets"
          hint="NEP MDC / AEC / VAC"
        />
        <StatCard
          icon="calendar"
          tone="blue"
          value={weeklySessionCount(dataset)}
          label="Weekly sessions"
          hint="core + electives + fixed"
        />
        <StatCard
          icon="table"
          tone="green"
          value={
            <>
              {String(demand.classroom_periods ?? '—')}{' '}
              <span className="stat-times">/ {String(capacity.classroom_slots ?? '—')}</span>
            </>
          }
          label="Classroom demand / slots"
          hint="periods vs. available room-slots"
        />
        <StatCard
          icon="zap"
          tone="amber"
          value={
            <>
              {String(demand.lab_periods ?? '—')}{' '}
              <span className="stat-times">/ {String(capacity.lab_slots ?? '—')}</span>
            </>
          }
          label="Lab demand / slots"
          hint="periods vs. available lab-slots"
        />
      </div>

      <div className="tabs" role="tablist" aria-label="Dataset sections">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            className={`tab ${tab === t.id ? 'active' : ''}`}
            onClick={() => {
              setTab(t.id);
              setQuery('');
            }}
          >
            {t.label}
            <span className="tab-count">{tabCounts[t.id]}</span>
          </button>
        ))}
      </div>

      <div className="filter-bar filter-bar-compact">
        <div className="search-box">
          <Icon name="search" size={16} />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={SEARCH_HINTS[tab]}
            aria-label={`Search ${TABS.find((t) => t.id === tab)?.label}`}
          />
          {query && (
            <button type="button" className="search-clear" onClick={() => setQuery('')} aria-label="Clear search">
              <Icon name="x" size={14} />
            </button>
          )}
        </div>
        {query && (
          <span className="muted filter-note">
            Showing {
              { divisions: divisions.length, faculty: faculty.length, rooms: rooms.length, courses: courses.length, baskets: baskets.length, fixed: fixed.length }[tab]
            } of {tabCounts[tab]} row(s)
          </span>
        )}
      </div>

      <div className="table-wrap">
        {tab === 'divisions' && (
          <table className="data">
            <thead>
              <tr>
                <th>ID</th>
                <th>Name</th>
                <th>Department</th>
                <th>Year</th>
                <th>Size</th>
                <th>Batches</th>
              </tr>
            </thead>
            <tbody>{tables.divisions.body}</tbody>
          </table>
        )}
        {tab === 'faculty' && (
          <table className="data">
            <thead>
              <tr>
                <th>ID</th>
                <th>Name</th>
                <th>Department</th>
                <th>Max / week</th>
                <th>Max / day</th>
                <th>Unavailable</th>
                <th>Tags</th>
              </tr>
            </thead>
            <tbody>{tables.faculty.body}</tbody>
          </table>
        )}
        {tab === 'rooms' && (
          <table className="data">
            <thead>
              <tr>
                <th>ID</th>
                <th>Name</th>
                <th>Kind</th>
                <th>Capacity</th>
                <th>Tags</th>
              </tr>
            </thead>
            <tbody>{tables.rooms.body}</tbody>
          </table>
        )}
        {tab === 'courses' && (
          <table className="data">
            <thead>
              <tr>
                <th>ID</th>
                <th>Subject</th>
                <th>Division</th>
                <th>Faculty</th>
                <th>Kind</th>
                <th>Duration</th>
                <th>Sessions / wk</th>
                <th>Batch</th>
                <th>Room</th>
              </tr>
            </thead>
            <tbody>{tables.courses.body}</tbody>
          </table>
        )}
        {tab === 'baskets' && (
          <table className="data">
            <thead>
              <tr>
                <th>ID</th>
                <th>Name</th>
                <th>Type</th>
                <th>Sessions / wk</th>
                <th>Options (run together)</th>
              </tr>
            </thead>
            <tbody>{tables.baskets.body}</tbody>
          </table>
        )}
        {tab === 'fixed' && (
          <table className="data">
            <thead>
              <tr>
                <th>ID</th>
                <th>Title</th>
                <th>Division</th>
                <th>Faculty</th>
                <th>Day</th>
                <th>Period</th>
                <th>Duration</th>
                <th>Room</th>
              </tr>
            </thead>
            <tbody>{tables.fixed.body}</tbody>
          </table>
        )}
      </div>

      <ConfirmDialog
        open={confirmResetOpen}
        title="Reset dataset to seed?"
        message="This replaces the active dataset with the seeded sample college. Saved schedules keep their own dataset snapshots."
        confirmLabel="Reset dataset"
        tone="danger"
        busy={busy}
        onCancel={() => {
          if (!busy) setConfirmResetOpen(false);
        }}
        onConfirm={() => void handleReset()}
      />
    </div>
  );
}
