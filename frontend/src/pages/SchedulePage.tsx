import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  ApiError,
  deleteSchedule,
  downloadExport,
  getSchedule,
  listVersions,
  moveAssignment,
  publishSchedule,
  rollbackVersion,
  suggestSubstitutes,
  verifySchedule,
  whereCanThisGo,
} from '../api';
import MetricsGrid from '../components/MetricsGrid';
import TimetableGrid from '../components/TimetableGrid';
import {
  eligibleRoomsForAssignment,
  filterAssignments,
  formatDate,
  kindLabel,
  profileTitle,
  statusInfo,
  type ViewBy,
} from '../helpers';
import { useDataset } from '../hooks';
import type {
  Assignment,
  MoveResponse,
  SubstituteResponse,
  Timetable,
  VersionSummary,
  Violation,
} from '../types';

export default function SchedulePage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { dataset } = useDataset();

  const [schedule, setSchedule] = useState<Timetable | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [viewBy, setViewBy] = useState<ViewBy>('division');
  const [target, setTarget] = useState('');
  const [resolve, setResolve] = useState(false);

  const [busy, setBusy] = useState(false);
  const [verifyBusy, setVerifyBusy] = useState(false);
  const [exportBusy, setExportBusy] = useState<'xlsx' | 'csv' | null>(null);
  const [suggest, setSuggest] = useState<{
    selected: Assignment;
    slots: Set<string>;
    rooms: Map<string, string>;
  } | null>(null);
  const [suggestBusy, setSuggestBusy] = useState(false);
  const [versions, setVersions] = useState<VersionSummary[] | null>(null);
  const [versionsBusy, setVersionsBusy] = useState(false);
  const [subsFor, setSubsFor] = useState<string | null>(null);
  const [subsResult, setSubsResult] = useState<SubstituteResponse | null>(null);
  const [subsError, setSubsError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [violations, setViolations] = useState<Violation[]>([]);
  const [verification, setVerification] = useState<{
    checked: boolean;
    valid: boolean;
    violations: Violation[];
  }>({ checked: false, valid: true, violations: [] });

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    setSchedule(null);
    setMessage(null);
    setViolations([]);
    setSuggest(null);
    setVersions(null);
    setSubsResult(null);
    setSubsError(null);
    setVerification({ checked: false, valid: true, violations: [] });
    getSchedule(id)
      .then((s) => {
        setSchedule(s);
        setError(null);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : 'Failed to load schedule'))
      .finally(() => setLoading(false));
  }, [id]);

  const options = useMemo(() => {
    if (!dataset) return [] as { id: string; label: string }[];
    if (viewBy === 'division') {
      return dataset.divisions.map((d) => ({ id: d.id, label: `${d.id} — ${d.name}` }));
    }
    if (viewBy === 'faculty') {
      return dataset.faculty.map((f) => ({ id: f.id, label: `${f.name} (${f.department})` }));
    }
    if (viewBy === 'room') {
      return dataset.rooms.map((r) => ({ id: r.id, label: `${r.id} — ${r.name}` }));
    }
    return dataset.baskets.map((b) => ({ id: b.id, label: `${b.id} — ${b.name}` }));
  }, [dataset, viewBy]);

  useEffect(() => {
    if (options.length > 0 && !options.some((o) => o.id === target)) {
      setTarget(options[0].id);
    }
  }, [options, target]);

  useEffect(() => {
    setSuggest(null);
    setSubsResult(null);
    setSubsError(null);
  }, [viewBy, target]);

  const filtered = useMemo(() => {
    if (!schedule) return [];
    return filterAssignments(schedule.assignments, viewBy, target);
  }, [schedule, viewBy, target]);

  function applyResponse(resp: MoveResponse, label: string) {
    if (resp.valid && resp.schedule) {
      setSchedule(resp.schedule);
      setMessage(`${label} — saved as version ${resp.schedule.version}.`);
      setViolations([]);
      setVerification({ checked: true, valid: true, violations: [] });
      if (versions !== null && id) {
        listVersions(id)
          .then((r) => setVersions(r.versions))
          .catch(() => undefined);
      }
    } else {
      setViolations(resp.violations);
      setMessage(`${label} — ${resp.violations.length} conflict(s) found.`);
    }
  }

  async function handleMove(
    primary: Assignment,
    day: string,
    period: number,
    roomHint?: string,
  ) {
    if (!id || !dataset || busy) return;
    setBusy(true);
    setMessage(null);
    setViolations([]);
    setSuggest(null);
    try {
      if (primary.source === 'elective') {
        const resp = await moveAssignment(id, {
          assignment_id: primary.id,
          day,
          period,
          room_id: roomHint ?? primary.room_id ?? '',
          resolve: false,
        });
        applyResponse(resp, `Moved "${primary.subject}" to ${day} period ${period}`);
        return;
      }

      const rooms = eligibleRoomsForAssignment(dataset, primary);
      if (resolve) {
        const roomId =
          primary.room_id && rooms.some((r) => r.id === primary.room_id)
            ? primary.room_id
            : rooms[0]?.id ?? primary.room_id ?? '';
        const resp = await moveAssignment(id, {
          assignment_id: primary.id,
          day,
          period,
          room_id: roomId,
          resolve: true,
          time_limit: 2,
        });
        applyResponse(
          resp,
          `Moved "${primary.subject}" to ${day} period ${period} and re-solved around it`,
        );
        return;
      }

      const ordered: string[] = [];
      if (roomHint) ordered.push(roomHint);
      if (primary.room_id && !ordered.includes(primary.room_id)) ordered.push(primary.room_id);
      for (const r of rooms) if (!ordered.includes(r.id)) ordered.push(r.id);
      if (ordered.length === 0) ordered.push(primary.room_id ?? '');

      let last: MoveResponse | null = null;
      for (const roomId of ordered) {
        const resp = await moveAssignment(id, {
          assignment_id: primary.id,
          day,
          period,
          room_id: roomId,
          resolve: false,
        });
        last = resp;
        if (resp.valid && resp.schedule) {
          applyResponse(resp, `Moved "${primary.subject}" to ${day} period ${period} (room ${roomId})`);
          return;
        }
      }
      if (last) applyResponse(last, `Could not move "${primary.subject}" to ${day} period ${period}`);
    } catch (e) {
      if (e instanceof ApiError) setMessage(e.message);
      else setMessage(e instanceof Error ? e.message : 'Move failed');
    } finally {
      setBusy(false);
    }
  }

  async function handleSelect(primary: Assignment) {
    if (!id) return;
    if (suggest && suggest.selected.id === primary.id) {
      setSuggest(null);
      return;
    }
    setSuggestBusy(true);
    setMessage(null);
    try {
      const res = await whereCanThisGo(id, primary.id);
      const slots = new Set<string>();
      const rooms = new Map<string, string>();
      for (const p of res.placements) {
        const key = `${p.day}|${p.period}`;
        slots.add(key);
        if (!rooms.has(key)) rooms.set(key, p.room_id);
      }
      setSuggest({ selected: primary, slots, rooms });
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Could not compute placements');
    } finally {
      setSuggestBusy(false);
    }
  }

  function handlePickSlot(day: string, period: number) {
    if (!suggest) return;
    const room = suggest.rooms.get(`${day}|${period}`);
    const primary = suggest.selected;
    setSuggest(null);
    void handleMove(primary, day, period, room);
  }

  async function loadVersions() {
    if (!id) return;
    setVersionsBusy(true);
    try {
      const res = await listVersions(id);
      setVersions(res.versions);
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Could not load version history');
    } finally {
      setVersionsBusy(false);
    }
  }

  async function toggleHistory() {
    if (versions !== null) {
      setVersions(null);
    } else {
      await loadVersions();
    }
  }

  async function handleRollback(version: number) {
    if (!id) return;
    if (
      !window.confirm(
        `Restore version ${version}? The current state is kept in history as a snapshot.`,
      )
    ) {
      return;
    }
    try {
      const restored = await rollbackVersion(id, version);
      setSchedule(restored);
      setVerification({ checked: true, valid: true, violations: [] });
      setViolations([]);
      setMessage(`Restored version ${version} — saved as new version ${restored.version}.`);
      await loadVersions();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Rollback failed');
    }
  }

  const facultyClasses = useMemo(() => {
    if (viewBy !== 'faculty' || !dataset) return [];
    const order = new Map(dataset.grid.days.map((d, i) => [d, i]));
    return filtered
      .filter((a) => a.source !== 'fixed' && a.faculty_id === target)
      .sort(
        (a, b) =>
          (order.get(a.day) ?? 0) - (order.get(b.day) ?? 0) ||
          a.period - b.period,
      );
  }, [filtered, viewBy, target, dataset]);

  async function findSubstitutes(a: Assignment) {
    if (!id || !a.faculty_id) return;
    setSubsFor(a.id);
    setSubsError(null);
    setSubsResult(null);
    try {
      const res = await suggestSubstitutes(id, a.faculty_id, a.day, a.period);
      setSubsResult(res);
    } catch (e) {
      setSubsError(e instanceof Error ? e.message : 'Could not fetch substitutes');
    } finally {
      setSubsFor(null);
    }
  }

  async function handleVerify() {
    if (!id) return;
    setVerifyBusy(true);
    try {
      const res = await verifySchedule(id);
      setVerification({ checked: true, valid: res.valid, violations: res.violations });
      setMessage(
        res.valid
          ? 'Independent verifier: 0 violations — schedule is valid.'
          : `Independent verifier found ${res.violations.length} violation(s).`,
      );
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Verification failed');
    } finally {
      setVerifyBusy(false);
    }
  }

  async function handlePublish() {
    if (!id) return;
    try {
      const tt = await publishSchedule(id);
      setSchedule(tt);
      setMessage('Published — this timetable is now the live schedule for students.');
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Publish failed');
    }
  }

  async function handleExport(kind: 'xlsx' | 'csv') {
    if (!id) return;
    setExportBusy(kind);
    try {
      await downloadExport(id, kind);
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Export failed');
    } finally {
      setExportBusy(null);
    }
  }

  async function handleDelete() {
    if (!id) return;
    if (!window.confirm('Delete this schedule permanently?')) return;
    try {
      await deleteSchedule(id);
      navigate('/schedules');
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Delete failed');
    }
  }

  if (loading) return <div className="alert">Loading schedule…</div>;
  if (error) return <div className="alert alert-error">{error}</div>;
  if (!schedule || !dataset) return <div className="alert">Schedule not found.</div>;

  const status = statusInfo(schedule.status);

  return (
    <div className="stack">
      <div className="sched-head">
        <div className="sched-title">
          <Link to="/schedules" className="muted" style={{ fontSize: '0.85rem' }}>
            ← All schedules
          </Link>
          <h1>{schedule.name}</h1>
          <div className="row">
            <span className="badge badge-purple">{profileTitle(schedule.profile)}</span>
            <span className={`badge ${status.cls}`}>{status.label}</span>
            <span className="badge">v{schedule.version}</span>
            {schedule.metrics && (
              <span className="badge badge-blue">score {schedule.metrics.score}</span>
            )}
            <span className="faint mono">{schedule.id}</span>
          </div>
        </div>
        <div className="sched-actions">
          <button className="btn btn-sm" onClick={handleVerify} disabled={verifyBusy}>
            {verifyBusy ? 'Verifying…' : 'Verify now'}
          </button>
          <button
            className="btn btn-primary btn-sm"
            onClick={handlePublish}
            disabled={schedule.status === 'published'}
          >
            {schedule.status === 'published' ? 'Published ✓' : 'Publish'}
          </button>
          <button className="btn btn-sm" onClick={toggleHistory} disabled={versionsBusy}>
            {versions !== null ? 'Hide history' : 'History'}
          </button>
          <button className="btn btn-sm" onClick={() => window.print()}>
            Print / PDF
          </button>
          <button
            className="btn btn-sm"
            onClick={() => handleExport('xlsx')}
            disabled={exportBusy !== null}
          >
            {exportBusy === 'xlsx' ? 'Exporting…' : 'Export Excel'}
          </button>
          <button
            className="btn btn-sm"
            onClick={() => handleExport('csv')}
            disabled={exportBusy !== null}
          >
            {exportBusy === 'csv' ? 'Exporting…' : 'CSV'}
          </button>
          <button className="btn btn-danger btn-sm" onClick={handleDelete}>
            Delete
          </button>
        </div>
      </div>

      {schedule.metrics && (
        <div className="card">
          <MetricsGrid metrics={schedule.metrics} />
        </div>
      )}

      {versions !== null && (
        <div className="card">
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <h3>Version history</h3>
            <span className="muted" style={{ fontSize: '0.82rem' }}>
              Current: v{schedule.version}
            </span>
          </div>
          <p>
            Every edit snapshots the previous version. Restoring a snapshot creates a new draft
            version, so nothing is ever lost.
          </p>
          {versions.length === 0 ? (
            <div className="alert mt-16">
              No previous snapshots yet — edit or move a class to create one.
            </div>
          ) : (
            <div className="table-wrap mt-16">
              <table className="data">
                <thead>
                  <tr>
                    <th>Version</th>
                    <th>Name</th>
                    <th>Profile</th>
                    <th>Score</th>
                    <th>Status</th>
                    <th>Saved</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {versions.map((v) => (
                    <tr key={v.version}>
                      <td>v{v.version}</td>
                      <td>{v.name}</td>
                      <td>
                        <span className="badge badge-purple">{profileTitle(v.profile)}</span>
                      </td>
                      <td>{v.score ?? '—'}</td>
                      <td>
                        <span className={`badge ${statusInfo(v.status).cls}`}>
                          {statusInfo(v.status).label}
                        </span>
                      </td>
                      <td className="muted">{formatDate(v.saved_at)}</td>
                      <td>
                        <button className="btn btn-sm" onClick={() => handleRollback(v.version)}>
                          Restore
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {message && (
        <div className={`alert ${verification.checked && verification.valid && violations.length === 0 ? 'alert-success' : 'alert-warning'}`}>
          {message}
        </div>
      )}

      {verification.checked && !verification.valid && verification.violations.length > 0 && (
        <div className="alert alert-error">
          <b>Verifier violations:</b>
          <ul className="violation-list">
            {verification.violations.map((v, i) => (
              <li key={i}>{v.message}</li>
            ))}
          </ul>
        </div>
      )}

      {violations.length > 0 && (
        <div className="alert alert-error">
          <b>Conflicts with this move:</b>
          <ul className="violation-list">
            {violations.map((v, i) => (
              <li key={i}>{v.message}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="card">
        <div className="tt-toolbar">
          <div className="row">
            <div className="segmented">
              {(['division', 'faculty', 'room', 'basket'] as ViewBy[]).map((v) => (
                <button
                  key={v}
                  className={viewBy === v ? 'active' : ''}
                  onClick={() => setViewBy(v)}
                >
                  {v[0].toUpperCase() + v.slice(1)}
                </button>
              ))}
            </div>
            <label className="field">
              <select value={target} onChange={(e) => setTarget(e.target.value)}>
                {options.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label
            className="checkbox"
            title="Pin the moved class and let CP-SAT rebuild the rest of the timetable around it"
          >
            <input
              type="checkbox"
              checked={resolve}
              onChange={(e) => setResolve(e.target.checked)}
            />
            Re-solve with CP-SAT around the move
          </label>
        </div>

        {busy && (
          <div className="alert alert-warning mb-16">
            <span className="spinner" style={{ display: 'inline-block', verticalAlign: -4 }} />{' '}
            {resolve ? 'Re-solving around your move…' : 'Checking move…'}
          </div>
        )}

        {suggestBusy && <div className="alert mb-16">Finding valid slots…</div>}

        {suggest && (
          <div className="alert alert-success mb-16">
            <div className="row" style={{ justifyContent: 'space-between' }}>
              <span>
                <b>{suggest.selected.subject}</b> — {suggest.slots.size} valid slot
                {suggest.slots.size === 1 ? '' : 's'} highlighted in green. Click one to move it
                there.
              </span>
              <button className="btn btn-sm" onClick={() => setSuggest(null)}>
                Cancel
              </button>
            </div>
          </div>
        )}

        <TimetableGrid
          dataset={dataset}
          assignments={filtered}
          editable
          busy={busy || suggestBusy}
          onMove={handleMove}
          selectedId={suggest?.selected.id ?? null}
          feasibleSlots={suggest?.slots ?? null}
          onSelect={handleSelect}
          onPickSlot={handlePickSlot}
        />

        <div className="legend">
          <span><span className="dot dot-lecture" />Lecture</span>
          <span><span className="dot dot-lab" />Lab (2 periods)</span>
          <span><span className="dot dot-elective" />NEP elective basket</span>
          <span><span className="dot dot-fixed" />Fixed class</span>
        </div>
        <p className="faint mt-8" style={{ fontSize: '0.8rem' }}>
          Drag any class onto an empty slot, or click a class to highlight every valid slot in green
          and click one to move it there. Every move is validated by the independent verifier;
          enable “Re-solve” to pin the moved class and let CP-SAT rebuild everything else around it.
          Elective baskets move as a group.
        </p>
      </div>

      {viewBy === 'faculty' && target && (
        <div className="card">
          <h3>Substitute suggestions</h3>
          <p>
            If this faculty member takes leave, pick a class to see qualified colleagues who are
            free at that exact time and within their load limits.
          </p>
          {facultyClasses.length === 0 ? (
            <div className="alert mt-16">This faculty member has no classes in the timetable.</div>
          ) : (
            <div className="table-wrap mt-16">
              <table className="data">
                <thead>
                  <tr>
                    <th>Day</th>
                    <th>Period</th>
                    <th>Subject</th>
                    <th>Type</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {facultyClasses.map((a) => (
                    <tr key={a.id}>
                      <td>{a.day}</td>
                      <td>
                        P{a.period}
                        {a.duration > 1 ? `–${a.period + a.duration - 1}` : ''}
                      </td>
                      <td>
                        {a.subject}
                        {a.batch ? ` · Batch ${a.batch}` : ''}
                      </td>
                      <td>{kindLabel(a.kind)}</td>
                      <td>
                        <button
                          className="btn btn-sm"
                          disabled={subsFor === a.id}
                          onClick={() => findSubstitutes(a)}
                        >
                          {subsFor === a.id ? 'Searching…' : 'Find substitute'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {subsError && <div className="alert alert-error mt-16">{subsError}</div>}

          {subsResult && (
            <div className="mt-16">
              <div className="alert alert-success">
                <b>Substitutes for {subsResult.subject}</b> — {subsResult.day} period{' '}
                {subsResult.period} (currently {subsResult.faculty_name})
              </div>
              {subsResult.candidates.length === 0 ? (
                <div className="alert alert-warning mt-8">
                  No qualified colleague is free at this slot.
                </div>
              ) : (
                <div className="table-wrap mt-8">
                  <table className="data">
                    <thead>
                      <tr>
                        <th>Faculty</th>
                        <th>Department</th>
                        <th>Why qualified</th>
                        <th>Weekly load</th>
                      </tr>
                    </thead>
                    <tbody>
                      {subsResult.candidates.map((c) => (
                        <tr key={c.faculty_id}>
                          <td>
                            <b>{c.name}</b>
                          </td>
                          <td>{c.department}</td>
                          <td>{c.reasons.join(' · ')}</td>
                          <td>
                            {c.weekly_load} / {c.max_per_week} periods
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
