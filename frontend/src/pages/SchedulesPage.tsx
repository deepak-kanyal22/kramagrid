import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { deleteSchedule, listSchedules, publishSchedule } from '../api';
import { formatDate, profileTitle, statusInfo } from '../helpers';
import type { ScheduleSummary } from '../types';

export default function SchedulesPage() {
  const [schedules, setSchedules] = useState<ScheduleSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    listSchedules()
      .then((d) => {
        setSchedules(d.schedules);
        setError(null);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Failed to load schedules'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handlePublish(id: string) {
    setBusyId(id);
    try {
      await publishSchedule(id);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Publish failed');
    } finally {
      setBusyId(null);
    }
  }

  async function handleDelete(id: string) {
    if (!window.confirm('Delete this schedule permanently?')) return;
    setBusyId(id);
    try {
      await deleteSchedule(id);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Delete failed');
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <div className="eyebrow">Schedules</div>
          <h1>Saved timetables</h1>
          <p>Every generated variant, manual edit and publish is versioned here.</p>
        </div>
        <Link to="/generate" className="btn btn-primary">
          + Generate new
        </Link>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {loading ? (
        <div className="alert">Loading schedules…</div>
      ) : schedules.length === 0 ? (
        <div className="card empty">
          <p>No schedules yet.</p>
          <div className="row mt-16" style={{ justifyContent: 'center' }}>
            <Link to="/generate" className="btn btn-primary">
              Generate your first timetable
            </Link>
          </div>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th>Schedule</th>
                <th>Profile</th>
                <th>Score</th>
                <th>Rooms</th>
                <th>Gaps</th>
                <th>Status</th>
                <th>Version</th>
                <th>Created</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {schedules.map((s) => {
                const st = statusInfo(s.status);
                return (
                  <tr key={s.id}>
                    <td>
                      <Link to={`/schedule/${s.id}`}>
                        <b>{s.name}</b>
                      </Link>
                      <div className="faint mono">{s.id}</div>
                    </td>
                    <td>
                      <span className="badge badge-purple">{profileTitle(s.profile)}</span>
                    </td>
                    <td>{s.score ?? '—'}</td>
                    <td>{s.metrics ? s.metrics.rooms_used : '—'}</td>
                    <td>{s.metrics ? s.metrics.student_gaps : '—'}</td>
                    <td>
                      <span className={`badge ${st.cls}`}>{st.label}</span>
                    </td>
                    <td>v{s.version}</td>
                    <td className="muted">{formatDate(s.created_at)}</td>
                    <td>
                      <div className="row" style={{ gap: 6 }}>
                        <Link to={`/schedule/${s.id}`} className="btn btn-sm">
                          Open
                        </Link>
                        {s.status !== 'published' && (
                          <button
                            className="btn btn-sm"
                            disabled={busyId === s.id}
                            onClick={() => handlePublish(s.id)}
                          >
                            Publish
                          </button>
                        )}
                        <button
                          className="btn btn-danger btn-sm"
                          disabled={busyId === s.id}
                          onClick={() => handleDelete(s.id)}
                        >
                          Delete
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
    </div>
  );
}
