import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { deleteSchedule, listSchedules, publishSchedule } from '../api';
import ConfirmDialog from '../components/ConfirmDialog';
import { Icon } from '../components/Icons';
import PageHeader from '../components/PageHeader';
import { SkeletonLine } from '../components/Skeleton';
import { useToast } from '../components/Toast';
import { formatDate, profileTitle, statusInfo } from '../helpers';
import type { ScheduleSummary } from '../types';

type StatusFilter = 'all' | 'published' | 'draft' | 'archived';

const FILTERS: { id: StatusFilter; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'published', label: 'Published' },
  { id: 'draft', label: 'Drafts' },
  { id: 'archived', label: 'Archived' },
];

export default function SchedulesPage() {
  const { notify } = useToast();
  const [schedules, setSchedules] = useState<ScheduleSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<ScheduleSummary | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<StatusFilter>('all');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const d = await listSchedules();
      setSchedules(d.schedules);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load schedules');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handlePublish(s: ScheduleSummary) {
    setBusyId(s.id);
    try {
      await publishSchedule(s.id);
      notify(`Published "${s.name}" — it is now the live student timetable.`, 'success');
      await load();
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Publish failed', 'error');
    } finally {
      setBusyId(null);
    }
  }

  function handleDelete(s: ScheduleSummary) {
    setPendingDelete(s);
  }

  async function confirmDelete() {
    if (!pendingDelete || deleteBusy) return;
    const target = pendingDelete;
    setDeleteBusy(true);
    setBusyId(target.id);
    try {
      await deleteSchedule(target.id);
      notify(`Deleted "${target.name}".`, 'success');
      await load();
      setPendingDelete(null);
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Delete failed', 'error');
    } finally {
      setDeleteBusy(false);
      setBusyId(null);
    }
  }

  const counts = useMemo(() => {
    const base: Record<StatusFilter, number> = { all: schedules.length, published: 0, draft: 0, archived: 0 };
    for (const s of schedules) {
      if (s.status === 'published') base.published += 1;
      else if (s.status === 'archived') base.archived += 1;
      else base.draft += 1;
    }
    return base;
  }, [schedules]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return schedules.filter((s) => {
      const status = s.status === 'published' || s.status === 'archived' ? s.status : 'draft';
      if (filter !== 'all' && status !== filter) return false;
      if (!q) return true;
      return `${s.name} ${s.id} ${profileTitle(s.profile)} ${s.status}`.toLowerCase().includes(q);
    });
  }, [schedules, query, filter]);

  const bestScore = useMemo(() => {
    const scores = schedules.map((s) => s.score).filter((x): x is number => typeof x === 'number');
    return scores.length ? Math.max(...scores) : null;
  }, [schedules]);

  return (
    <div className="stack">
      <PageHeader
        eyebrow="Schedules"
        icon="calendar"
        title="Saved timetables"
        description="Every generated variant, manual edit and publish is versioned here."
        actions={
          <Link to="/generate" className="btn btn-primary">
            <Icon name="plus" size={16} /> Generate new
          </Link>
        }
      />

      {error && (
        <div className="alert alert-error">
          <div className="alert-title">
            <Icon name="alert" size={16} /> {error}
          </div>
        </div>
      )}

      {loading && schedules.length === 0 ? (
        <div className="card">
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <SkeletonLine width={180} height={14} />
            <SkeletonLine width={140} height={32} />
          </div>
          <div className="mt-16">
            {[0, 1, 2, 3].map((i) => (
              <SkeletonLine key={i} width="100%" height={46} style={{ marginTop: 8 }} />
            ))}
          </div>
        </div>
      ) : schedules.length === 0 ? (
        <div className="card empty empty-state">
          <span className="empty-icon">
            <Icon name="calendar" size={26} />
          </span>
          <h3>No schedules yet</h3>
          <p>Generate your first set of timetable variants to see them here.</p>
          <Link to="/generate" className="btn btn-primary mt-16">
            <Icon name="sparkles" size={16} /> Generate your first timetable
          </Link>
        </div>
      ) : (
        <>
          <div className="summary-strip">
            <div className="summary-pill">
              <span className="summary-icon tone-blue">
                <Icon name="layers" size={16} />
              </span>
              <div>
                <b>{counts.all}</b>
                <span>total schedules</span>
              </div>
            </div>
            <div className="summary-pill">
              <span className="summary-icon tone-green">
                <Icon name="check" size={16} />
              </span>
              <div>
                <b>{counts.published}</b>
                <span>published</span>
              </div>
            </div>
            <div className="summary-pill">
              <span className="summary-icon tone-amber">
                <Icon name="clock" size={16} />
              </span>
              <div>
                <b>{counts.draft}</b>
                <span>drafts</span>
              </div>
            </div>
            <div className="summary-pill">
              <span className="summary-icon tone-violet">
                <Icon name="trendingUp" size={16} />
              </span>
              <div>
                <b>{bestScore ?? '—'}</b>
                <span>best score</span>
              </div>
            </div>
          </div>

          <div className="filter-bar">
            <div className="search-box">
              <Icon name="search" size={16} />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search by name, ID or profile…"
                aria-label="Search schedules"
              />
            </div>
            <div className="segmented" role="tablist" aria-label="Filter by status">
              {FILTERS.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  role="tab"
                  aria-selected={filter === f.id}
                  className={filter === f.id ? 'active' : ''}
                  onClick={() => setFilter(f.id)}
                >
                  {f.label}
                  <span className="seg-count">{counts[f.id]}</span>
                </button>
              ))}
            </div>
          </div>

          {filtered.length === 0 ? (
            <div className="card empty empty-state">
              <span className="empty-icon">
                <Icon name="search" size={24} />
              </span>
              <h3>No schedules match</h3>
              <p>Try a different search term or status filter.</p>
              <button
                type="button"
                className="btn btn-sm mt-16"
                onClick={() => {
                  setQuery('');
                  setFilter('all');
                }}
              >
                Clear filters
              </button>
            </div>
          ) : (
            <div className="table-wrap">
              <table className="data schedules-table">
                <thead>
                  <tr>
                    <th>Schedule</th>
                    <th>Profile</th>
                    <th>Score</th>
                    <th>Metrics</th>
                    <th>Status</th>
                    <th>Version</th>
                    <th>Created</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((s) => {
                    const st = statusInfo(s.status);
                    const busy = busyId === s.id;
                    return (
                      <tr key={s.id}>
                        <td>
                          <Link to={`/schedule/${s.id}`} className="sched-link">
                            <span className="sched-link-icon">
                              <Icon name="calendar" size={15} />
                            </span>
                            <span>
                              <b>{s.name}</b>
                              <span className="faint mono">{s.id}</span>
                            </span>
                          </Link>
                        </td>
                        <td>
                          <span className="badge badge-purple">{profileTitle(s.profile)}</span>
                        </td>
                        <td>
                          {s.score !== null ? (
                            <span className="score-inline">{s.score}</span>
                          ) : (
                            <span className="faint">—</span>
                          )}
                        </td>
                        <td>
                          {s.metrics ? (
                            <span className="metric-chips">
                              <span className="chip">{s.metrics.rooms_used} rooms</span>
                              <span className="chip">{s.metrics.student_gaps} gaps</span>
                              <span className="chip">{s.metrics.late_periods} late</span>
                            </span>
                          ) : (
                            <span className="faint">—</span>
                          )}
                        </td>
                        <td>
                          <span className={`badge ${st.cls}`}>{st.label}</span>
                        </td>
                        <td>v{s.version}</td>
                        <td className="muted">{formatDate(s.created_at)}</td>
                        <td>
                          <div className="row table-actions">
                            <Link to={`/schedule/${s.id}`} className="btn btn-sm">
                              Open
                            </Link>
                            {s.status !== 'published' && (
                              <button
                                type="button"
                                className="btn btn-sm"
                                disabled={busy}
                                onClick={() => handlePublish(s)}
                              >
                                <Icon name="check" size={14} /> Publish
                              </button>
                            )}
                            <button
                              type="button"
                              className="btn btn-danger btn-sm btn-icon"
                              disabled={busy}
                              onClick={() => handleDelete(s)}
                              aria-label={`Delete ${s.name}`}
                              title="Delete schedule"
                            >
                              <Icon name="trash" size={14} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}

      <ConfirmDialog
        open={pendingDelete !== null}
        title="Delete schedule?"
        message={
          pendingDelete
            ? `“${pendingDelete.name}” and its version history will be permanently deleted. This cannot be undone.`
            : ''
        }
        confirmLabel="Delete schedule"
        tone="danger"
        busy={deleteBusy}
        onCancel={() => {
          if (!deleteBusy) setPendingDelete(null);
        }}
        onConfirm={() => void confirmDelete()}
      />
    </div>
  );
}
