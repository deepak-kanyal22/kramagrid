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
import { Icon } from '../components/Icons';
import ConfirmDialog from '../components/ConfirmDialog';
import MetricsGrid from '../components/MetricsGrid';
import { SkeletonLine } from '../components/Skeleton';
import TimetableGrid from '../components/TimetableGrid';
import { useToast } from '../components/Toast';
import {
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
  Placement,
  SubstituteResponse,
  Timetable,
  VersionSummary,
  Violation,
} from '../types';

const VIEW_OPTIONS: { id: ViewBy; label: string }[] = [
  { id: 'division', label: 'Division' },
  { id: 'faculty', label: 'Faculty' },
  { id: 'room', label: 'Room' },
  { id: 'basket', label: 'Basket' },
];

function ScheduleSkeleton() {
  return (
    <div className="stack" role="status" aria-live="polite">
      <span className="sr-only">Loading schedule…</span>
      <div className="card">
        <SkeletonLine width={120} height={12} />
        <SkeletonLine width="44%" height={30} style={{ marginTop: 14 }} />
        <SkeletonLine width="62%" height={14} style={{ marginTop: 12 }} />
        <SkeletonLine width="100%" height={34} style={{ marginTop: 16 }} />
      </div>
      <div className="card">
        <SkeletonLine width={160} height={16} />
        <SkeletonLine width="100%" height={78} style={{ marginTop: 14 }} />
      </div>
      <div className="card">
        <SkeletonLine width={220} height={16} />
        <SkeletonLine width="100%" height={420} style={{ marginTop: 16 }} />
      </div>
    </div>
  );
}

export default function SchedulePage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { notify } = useToast();
  const { dataset, loading: datasetLoading, error: datasetError } = useDataset();

  const [schedule, setSchedule] = useState<Timetable | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [viewBy, setViewBy] = useState<ViewBy>('division');
  const [target, setTarget] = useState('');
  const [resolve, setResolve] = useState(false);

  const [busy, setBusy] = useState(false);
  const [verifyBusy, setVerifyBusy] = useState(false);
  const [publishBusy, setPublishBusy] = useState(false);
  const [exportBusy, setExportBusy] = useState<'xlsx' | 'csv' | null>(null);
  const [suggest, setSuggest] = useState<{
    selected: Assignment;
    slots: Set<string>;
    placements: Map<string, Placement[]>;
  } | null>(null);
  const [slotChoice, setSlotChoice] = useState<{
    day: string;
    period: number;
    rooms: Placement[];
  } | null>(null);
  const [suggestBusy, setSuggestBusy] = useState(false);
  const [confirm, setConfirm] = useState<
    { kind: 'rollback'; version: number } | { kind: 'delete' } | null
  >(null);
  const [confirmBusy, setConfirmBusy] = useState(false);
  const [versions, setVersions] = useState<VersionSummary[] | null>(null);
  const [versionsBusy, setVersionsBusy] = useState(false);
  const [subsFor, setSubsFor] = useState<string | null>(null);
  const [subsResult, setSubsResult] = useState<SubstituteResponse | null>(null);
  const [subsError, setSubsError] = useState<string | null>(null);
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
    setViolations([]);
    setSuggest(null);
    setSlotChoice(null);
    setConfirm(null);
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
    setSlotChoice(null);
    setSubsResult(null);
    setSubsError(null);
  }, [viewBy, target]);

  const filtered = useMemo(() => {
    if (!schedule) return [];
    return filterAssignments(schedule.assignments, viewBy, target);
  }, [schedule, viewBy, target]);

  const selectedOption = options.find((o) => o.id === target);

  function applyResponse(resp: MoveResponse, label: string) {
    if (resp.valid && resp.schedule) {
      setSchedule(resp.schedule);
      setViolations([]);
      setVerification({ checked: true, valid: true, violations: [] });
      notify(`${label} — saved as version ${resp.schedule.version}.`, 'success');
      if (versions !== null && id) {
        listVersions(id)
          .then((r) => setVersions(r.versions))
          .catch(() => undefined);
      }
    } else {
      setViolations(resp.violations);
      notify(
        `${label} — ${resp.violations.length} conflict${resp.violations.length === 1 ? '' : 's'} found.`,
        'error',
      );
    }
  }

  async function handleMove(
    primary: Assignment,
    day: string,
    period: number,
    roomHint?: string,
  ) {
    if (!id || busy) return;
    setBusy(true);
    setViolations([]);
    setSuggest(null);
    setSlotChoice(null);
    try {
      // Let the server pick/validate the room in one request unless the user
      // explicitly chose one (room chooser for a slot with several options).
      const payload = {
        assignment_id: primary.id,
        day,
        period,
        ...(roomHint ? { room_id: roomHint } : {}),
      };

      if (primary.source === 'elective') {
        const resp = await moveAssignment(id, { ...payload, resolve: false });
        applyResponse(resp, `Moved "${primary.subject}" to ${day} period ${period}`);
        return;
      }

      if (resolve) {
        const resp = await moveAssignment(id, {
          ...payload,
          resolve: true,
          time_limit: 2,
        });
        applyResponse(
          resp,
          `Moved "${primary.subject}" to ${day} period ${period} and re-solved around it`,
        );
        return;
      }

      const resp = await moveAssignment(id, { ...payload, resolve: false });
      applyResponse(
        resp,
        `Moved "${primary.subject}" to ${day} period ${period}${
          roomHint ? ` (room ${roomHint})` : ''
        }`,
      );
    } catch (e) {
      if (e instanceof ApiError) notify(e.message, 'error');
      else notify(e instanceof Error ? e.message : 'Move failed', 'error');
    } finally {
      setBusy(false);
    }
  }

  async function handleSelect(primary: Assignment) {
    if (!id) return;
    if (suggest && suggest.selected.id === primary.id) {
      setSuggest(null);
      setSlotChoice(null);
      return;
    }
    setSuggestBusy(true);
    try {
      const res = await whereCanThisGo(id, primary.id);
      const slots = new Set<string>();
      const placements = new Map<string, Placement[]>();
      for (const p of res.placements) {
        const key = `${p.day}|${p.period}`;
        slots.add(key);
        const list = placements.get(key) ?? [];
        if (!list.some((x) => x.room_id === p.room_id)) list.push(p);
        placements.set(key, list);
      }
      setSuggest({ selected: primary, slots, placements });
      setSlotChoice(null);
      if (res.placements.length === 0) {
        notify(`No valid alternative slots found for "${primary.subject}".`, 'warning');
      }
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not compute placements', 'error');
    } finally {
      setSuggestBusy(false);
    }
  }

  function handlePickSlot(day: string, period: number) {
    if (!suggest || busy) return;
    const rooms = suggest.placements.get(`${day}|${period}`) ?? [];
    if (rooms.length === 0) {
      notify('No valid room is free at that slot.', 'warning');
      return;
    }
    if (rooms.length === 1) {
      const primary = suggest.selected;
      setSuggest(null);
      setSlotChoice(null);
      void handleMove(primary, day, period, rooms[0].room_id);
      return;
    }
    setSlotChoice({ day, period, rooms });
  }

  async function loadVersions() {
    if (!id) return;
    setVersionsBusy(true);
    try {
      const res = await listVersions(id);
      setVersions(res.versions);
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Could not load version history', 'error');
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
    setConfirm({ kind: 'rollback', version });
  }

  const facultyClasses = useMemo(() => {
    if (viewBy !== 'faculty' || !dataset) return [];
    const order = new Map(dataset.grid.days.map((d, i) => [d, i]));
    return filtered
      .filter((a) => a.source !== 'fixed' && a.faculty_id === target)
      .sort(
        (a, b) =>
          (order.get(a.day) ?? 0) - (order.get(b.day) ?? 0) || a.period - b.period,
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
      if (res.valid) {
        notify('Independent verifier: 0 violations — schedule is valid.', 'success');
      } else {
        notify(`Independent verifier found ${res.violations.length} violation(s).`, 'error');
      }
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Verification failed', 'error');
    } finally {
      setVerifyBusy(false);
    }
  }

  async function handlePublish() {
    if (!id) return;
    setPublishBusy(true);
    try {
      const tt = await publishSchedule(id);
      setSchedule(tt);
      notify('Published — this timetable is now the live schedule for students.', 'success');
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Publish failed', 'error');
    } finally {
      setPublishBusy(false);
    }
  }

  async function handleExport(kind: 'xlsx' | 'csv') {
    if (!id) return;
    setExportBusy(kind);
    try {
      await downloadExport(id, kind);
      notify(`Downloaded ${kind === 'xlsx' ? 'Excel workbook' : 'CSV export'}.`, 'success');
    } catch (e) {
      notify(e instanceof Error ? e.message : 'Export failed', 'error');
    } finally {
      setExportBusy(null);
    }
  }

  async function handleDelete() {
    if (!id) return;
    setConfirm({ kind: 'delete' });
  }

  async function handleConfirm() {
    if (!id || !confirm || confirmBusy) return;
    setConfirmBusy(true);
    try {
      if (confirm.kind === 'rollback') {
        const version = confirm.version;
        const restored = await rollbackVersion(id, version);
        setSchedule(restored);
        setVerification({ checked: true, valid: true, violations: [] });
        setViolations([]);
        setSuggest(null);
        setSlotChoice(null);
        notify(`Restored version ${version} — saved as new version ${restored.version}.`, 'success');
        await loadVersions();
      } else {
        const name = schedule?.name ?? 'schedule';
        await deleteSchedule(id);
        notify(`Deleted "${name}".`, 'success');
        navigate('/schedules');
      }
      setConfirm(null);
    } catch (e) {
      notify(
        e instanceof Error
          ? e.message
          : confirm.kind === 'rollback'
            ? 'Rollback failed'
            : 'Delete failed',
        'error',
      );
    } finally {
      setConfirmBusy(false);
    }
  }

  if (loading || datasetLoading) return <ScheduleSkeleton />;
  if (error) {
    return (
      <div className="alert alert-error">
        <div className="alert-title">
          <Icon name="alert" size={16} /> {error}
        </div>
        <Link to="/schedules" className="btn btn-sm mt-8">
          <Icon name="arrowLeft" size={14} /> Back to schedules
        </Link>
      </div>
    );
  }
  if (!schedule || !dataset) {
    return (
      <div className="alert alert-error">
        <div className="alert-title">
          <Icon name="alert" size={16} /> {datasetError ?? 'Schedule not found.'}
        </div>
        <Link to="/schedules" className="btn btn-sm mt-8">
          <Icon name="arrowLeft" size={14} /> Back to schedules
        </Link>
      </div>
    );
  }

  const status = statusInfo(schedule.status);
  const isPublished = schedule.status === 'published';
  const targetLabel =
    viewBy === 'faculty'
      ? 'Faculty member'
      : viewBy === 'room'
        ? 'Room'
        : viewBy === 'basket'
          ? 'Elective basket'
          : 'Division';

  return (
    <div className="stack">
      <div className="sched-hero">
        <div className="sched-head">
          <div className="sched-title">
            <Link to="/schedules" className="breadcrumb">
              <Icon name="arrowLeft" size={14} /> All schedules
            </Link>
            <h1>{schedule.name}</h1>
            <div className="sched-meta">
              <span className="badge badge-purple">
                <Icon name="target" size={12} /> {profileTitle(schedule.profile)}
              </span>
              <span className={`badge ${status.cls}`}>{status.label}</span>
              <span className="badge">v{schedule.version}</span>
              {schedule.metrics && (
                <span className="badge badge-blue">
                  <Icon name="trendingUp" size={12} /> score {schedule.metrics.score}
                </span>
              )}
              <span className="faint mono sched-id">{schedule.id}</span>
            </div>
          </div>
          <div className="sched-actions">
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={handlePublish}
              disabled={isPublished || publishBusy}
            >
              <Icon name={isPublished ? 'check' : 'play'} size={14} />
              {isPublished ? 'Published' : publishBusy ? 'Publishing…' : 'Publish'}
            </button>
            <button type="button" className="btn btn-sm" onClick={handleVerify} disabled={verifyBusy}>
              <Icon name="shield" size={14} />
              {verifyBusy ? 'Verifying…' : 'Verify'}
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={toggleHistory}
              disabled={versionsBusy}
              aria-expanded={versions !== null}
            >
              <Icon name="history" size={14} />
              {versions !== null ? 'Hide history' : versionsBusy ? 'Loading…' : 'History'}
            </button>
            <button type="button" className="btn btn-sm" onClick={() => window.print()}>
              <Icon name="printer" size={14} /> Print / PDF
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => handleExport('xlsx')}
              disabled={exportBusy !== null}
              title="Download Excel workbook with all sheets"
            >
              <Icon name="download" size={14} />
              {exportBusy === 'xlsx' ? 'Exporting…' : 'Excel'}
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => handleExport('csv')}
              disabled={exportBusy !== null}
              title="Download flat CSV of all assignments"
            >
              <Icon name="download" size={14} />
              {exportBusy === 'csv' ? 'Exporting…' : 'CSV'}
            </button>
            <button
              type="button"
              className="btn btn-danger btn-sm btn-icon"
              onClick={handleDelete}
              title="Delete schedule"
              aria-label="Delete schedule"
            >
              <Icon name="trash" size={14} />
            </button>
          </div>
        </div>
      </div>

      {schedule.metrics && (
        <div className="card">
          <div className="card-head">
            <div>
              <h3>
                <Icon name="barChart" size={17} /> Quality metrics
              </h3>
              <p>Composite score and operational metrics from the latest solve or edit.</p>
            </div>
          </div>
          <div className="mt-16">
            <MetricsGrid metrics={schedule.metrics} />
          </div>
        </div>
      )}

      {versions !== null && (
        <div className="card">
          <div className="card-head">
            <div>
              <h3>
                <Icon name="history" size={17} /> Version history
              </h3>
              <p>
                Every edit snapshots the previous version. Restoring a snapshot creates a new
                version and keeps the timetable&apos;s current draft or published state, so nothing
                is ever lost.
              </p>
            </div>
            <span className="badge badge-blue">Current: v{schedule.version}</span>
          </div>
          {versions.length === 0 ? (
            <div className="alert mt-16">
              <div className="alert-title">
                <Icon name="info" size={16} /> No previous snapshots yet
              </div>
              Edit or move a class to create one.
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
                      <td>
                        <span className="badge">v{v.version}</span>
                      </td>
                      <td>
                        <b>{v.name}</b>
                      </td>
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
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => handleRollback(v.version)}
                        >
                          <Icon name="refresh" size={14} /> Restore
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

      {verification.checked && !verification.valid && verification.violations.length > 0 && (
        <div className="alert alert-error">
          <div className="alert-title">
            <Icon name="shield" size={16} /> Verifier violations
          </div>
          <ul className="violation-list">
            {verification.violations.map((v, i) => (
              <li key={i}>{v.message}</li>
            ))}
          </ul>
        </div>
      )}

      {violations.length > 0 && (
        <div className="alert alert-error">
          <div className="alert-title">
            <Icon name="alert" size={16} /> Conflicts with this move
          </div>
          <ul className="violation-list">
            {violations.map((v, i) => (
              <li key={i}>{v.message}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="card">
        <div className="tt-toolbar">
          <div className="tt-toolbar-left">
            <div className="segmented" role="group" aria-label="View timetable by">
              {VIEW_OPTIONS.map((v) => (
                <button
                  key={v.id}
                  type="button"
                  aria-pressed={viewBy === v.id}
                  className={viewBy === v.id ? 'active' : ''}
                  onClick={() => setViewBy(v.id)}
                >
                  {v.label}
                </button>
              ))}
            </div>
            <label className="field toolbar-field">
              <span className="sr-only">{targetLabel}</span>
              <select
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                aria-label={targetLabel}
              >
                {options.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <span className="tt-view-meta">
              <Icon name="layers" size={14} />
              {filtered.length} session{filtered.length === 1 ? '' : 's'} in view
              {selectedOption && viewBy === 'division' ? (
                <span className="faint"> · includes elective baskets</span>
              ) : null}
            </span>
          </div>
          <label
            className="switch"
            title="Pin the moved class and let CP-SAT rebuild the rest of the timetable around it"
          >
            <input
              type="checkbox"
              checked={resolve}
              onChange={(e) => setResolve(e.target.checked)}
            />
            <span className="switch-track">
              <span className="switch-thumb" />
            </span>
            <span className="switch-copy">
              <b>Re-solve around move</b>
              <span>Pin the move, rebuild the rest with CP-SAT</span>
            </span>
          </label>
        </div>

        {busy && (
          <div className="alert alert-warning mb-16 tt-busy">
            <span className="spinner" aria-hidden />{' '}
            <span>
              {resolve
                ? 'Re-solving around your move with CP-SAT…'
                : 'Validating move and checking conflicts…'}
            </span>
          </div>
        )}

        {suggestBusy && (
          <div className="alert mb-16 tt-busy">
            <span className="spinner" aria-hidden />{' '}
            <span>Finding every valid slot for this class…</span>
          </div>
        )}

        {slotChoice && suggest ? (
          <div className="alert alert-success mb-16 suggest-banner">
            <span className="suggest-icon">
              <Icon name="target" size={17} />
            </span>
            <span className="suggest-copy">
              <b>{suggest.selected.subject}</b> → {slotChoice.day} period {slotChoice.period} —
              several rooms fit. Choose one:
            </span>
            <div className="suggest-rooms">
              {slotChoice.rooms.map((room) => (
                <button
                  key={room.room_id}
                  type="button"
                  className="btn btn-sm"
                  disabled={busy}
                  onClick={() => {
                    const primary = suggest.selected;
                    const { day, period } = slotChoice;
                    setSuggest(null);
                    setSlotChoice(null);
                    void handleMove(primary, day, period, room.room_id);
                  }}
                >
                  {room.room_name ?? room.room_id}
                </button>
              ))}
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setSlotChoice(null)}
              >
                Back
              </button>
            </div>
          </div>
        ) : (
          suggest && (
            <div className="alert alert-success mb-16 suggest-banner">
              <span className="suggest-icon">
                <Icon name="target" size={17} />
              </span>
              <span className="suggest-copy">
                <b>{suggest.selected.subject}</b> — {suggest.slots.size} valid placement
                {suggest.slots.size === 1 ? '' : 's'} found — free slots are highlighted in green.
                Click one to move it there.
              </span>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  setSuggest(null);
                  setSlotChoice(null);
                }}
              >
                Cancel
              </button>
            </div>
          )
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
          <span>
            <span className="dot dot-lecture" />
            Lecture
          </span>
          <span>
            <span className="dot dot-lab" />
            Lab (2 periods)
          </span>
          <span>
            <span className="dot dot-elective" />
            NEP elective basket
          </span>
          <span>
            <span className="dot dot-fixed" />
            Fixed class
          </span>
        </div>
        <div className="tt-help">
          <Icon name="info" size={16} />
          <span>
            Drag any class onto an empty slot, or click a class to highlight every valid slot in
            green and click one to move it there. Every move is validated by the independent
            verifier; enable “Re-solve” to pin the moved class and let CP-SAT rebuild everything
            else around it. Elective baskets move as a group; fixed classes stay locked.
          </span>
        </div>
      </div>

      {viewBy === 'faculty' && target && (
        <div className="card">
          <div className="card-head">
            <div>
              <h3>
                <Icon name="users" size={17} /> Substitute suggestions
              </h3>
              <p>
                If this faculty member takes leave, pick a class to see qualified colleagues who
                are free at that exact time and within their load limits.
              </p>
            </div>
          </div>
          {facultyClasses.length === 0 ? (
            <div className="alert mt-16">
              <div className="alert-title">
                <Icon name="info" size={16} /> No classes in the timetable
              </div>
              This faculty member has no classes in the timetable.
            </div>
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
                        <b>{a.subject}</b>
                        {a.batch ? ` · Batch ${a.batch}` : ''}
                      </td>
                      <td>{kindLabel(a.kind)}</td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-sm"
                          disabled={subsFor === a.id}
                          onClick={() => findSubstitutes(a)}
                        >
                          <Icon name="user" size={14} />
                          {subsFor === a.id ? 'Searching…' : 'Find substitute'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {subsError && (
            <div className="alert alert-error mt-16">
              <div className="alert-title">
                <Icon name="alert" size={16} /> {subsError}
              </div>
            </div>
          )}

          {subsResult && (
            <div className="mt-16">
              <div className="alert alert-success alert-inline">
                <Icon name="user" size={17} />
                <span>
                  <b>Substitutes for {subsResult.subject}</b> — {subsResult.day} period{' '}
                  {subsResult.period} (currently {subsResult.faculty_name})
                </span>
              </div>
              {subsResult.candidates.length === 0 ? (
                <div className="alert alert-warning mt-8">
                  <div className="alert-title">
                    <Icon name="alert" size={16} /> No qualified colleague is free at this slot.
                  </div>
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

      <ConfirmDialog
        open={confirm !== null}
        title={
          confirm?.kind === 'delete' ? 'Delete schedule?' : `Restore version ${confirm?.version}?`
        }
        message={
          confirm?.kind === 'delete'
            ? `“${schedule.name}” and its version history will be permanently deleted. This cannot be undone.`
            : `Restore version ${confirm?.version}? The current state is kept in history as a snapshot and the restored copy is saved as a new version.`
        }
        confirmLabel={confirm?.kind === 'delete' ? 'Delete schedule' : 'Restore version'}
        tone="danger"
        busy={confirmBusy}
        onCancel={() => {
          if (!confirmBusy) setConfirm(null);
        }}
        onConfirm={() => void handleConfirm()}
      />
    </div>
  );
}
