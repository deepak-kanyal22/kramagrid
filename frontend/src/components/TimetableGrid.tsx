import { useMemo, useState, type KeyboardEvent } from 'react';
import type { Assignment, Dataset } from '../types';
import { kindLabel, periodTime } from '../helpers';
import { Icon } from './Icons';

interface Props {
  dataset: Dataset;
  assignments: Assignment[];
  editable?: boolean;
  busy?: boolean;
  onMove?: (primary: Assignment, day: string, period: number) => void;
  selectedId?: string | null;
  feasibleSlots?: Set<string> | null;
  onSelect?: (primary: Assignment) => void;
  onPickSlot?: (day: string, period: number) => void;
}

interface CellGroup {
  key: string;
  day: string;
  period: number;
  kind: string;
  duration: number;
  items: Assignment[];
}

function activateOnKey(e: KeyboardEvent<HTMLElement>, action: () => void) {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault();
    action();
  }
}

export default function TimetableGrid({
  dataset,
  assignments,
  editable = false,
  busy = false,
  onMove,
  selectedId = null,
  feasibleSlots = null,
  onSelect,
  onPickSlot,
}: Props) {
  const [dragItem, setDragItem] = useState<Assignment | null>(null);
  const [dragOver, setDragOver] = useState<string | null>(null);

  const { days, periods, lunchAfter, lunchLabel } = useMemo(
    () => ({
      days: dataset.grid.days,
      periods: Array.from({ length: dataset.grid.periods_per_day }, (_, i) => i + 1),
      lunchAfter: dataset.grid.lunch_after,
      lunchLabel: dataset.grid.lunch_label,
    }),
    [dataset],
  );

  const { cells, covered } = useMemo(() => {
    const map = new Map<string, CellGroup>();
    const electiveGroups = new Map<string, Assignment[]>();
    for (const a of assignments) {
      const key = `${a.day}|${a.period}`;
      if (a.source === 'elective') {
        const list = electiveGroups.get(key) ?? [];
        list.push(a);
        electiveGroups.set(key, list);
      } else {
        map.set(key, {
          key,
          day: a.day,
          period: a.period,
          kind: a.kind,
          duration: a.duration,
          items: [a],
        });
      }
    }
    for (const [key, items] of electiveGroups.entries()) {
      const first = items[0];
      map.set(key, {
        key,
        day: first.day,
        period: first.period,
        kind: 'elective',
        duration: Math.max(...items.map((x) => x.duration)),
        items: items.slice().sort((x, y) => (x.option_id ?? '').localeCompare(y.option_id ?? '')),
      });
    }
    const coveredSet = new Set<string>();
    for (const group of map.values()) {
      const span = spanFor(group.period, group.duration, dataset.grid.periods_per_day, lunchAfter);
      for (let p = group.period + 1; p < group.period + span; p++) {
        coveredSet.add(`${group.day}|${p}`);
      }
    }
    return { cells: map, covered: coveredSet };
  }, [assignments, dataset, lunchAfter]);

  function spanFor(period: number, duration: number, P: number, lunch: number): number {
    let span = 1;
    while (span < duration) {
      const next = period + span;
      if (next > P) break;
      if (period <= lunch && next > lunch) break;
      span += 1;
    }
    return span;
  }

  function handleDragStart(e: React.DragEvent, group: CellGroup) {
    if (!editable || busy) {
      e.preventDefault();
      return;
    }
    const primary = group.items[0];
    if (!primary || primary.source === 'fixed') {
      e.preventDefault();
      return;
    }
    setDragItem(primary);
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', primary.id);
  }

  function handleDragEnd() {
    setDragItem(null);
    setDragOver(null);
  }

  function handleDragOver(e: React.DragEvent, key: string) {
    if (!editable || !dragItem || busy) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    if (dragOver !== key) setDragOver(key);
  }

  function handleDrop(e: React.DragEvent, day: string, period: number) {
    e.preventDefault();
    if (!editable || !dragItem || busy) return;
    const primary = dragItem;
    setDragItem(null);
    setDragOver(null);
    const here = cells.get(`${day}|${period}`);
    if (here && here.items.some((x) => x.id === primary.id)) return; // dropped on itself
    if (here) return; // occupied cells are not drop targets
    onMove?.(primary, day, period);
  }

  function renderBlock(group: CellGroup) {
    const primary = group.items[0];
    const draggable = editable && !busy && primary.source !== 'fixed';
    const kindClass = group.kind === 'elective' ? 'elective' : group.kind;
    const selected = !!selectedId && primary.id === selectedId;
    const selectable = editable && !busy && primary.source !== 'fixed' && !!onSelect;

    if (group.kind === 'elective') {
      return (
        <div
          className={`block ${kindClass} ${selected ? 'selected' : ''}`}
          draggable={draggable}
          onDragStart={(e) => handleDragStart(e, group)}
          onDragEnd={handleDragEnd}
          onClick={selectable ? () => onSelect?.(primary) : undefined}
          onKeyDown={
            selectable ? (e) => activateOnKey(e, () => onSelect?.(primary)) : undefined
          }
          role={selectable ? 'button' : undefined}
          tabIndex={selectable ? 0 : undefined}
          aria-pressed={selectable ? selected : undefined}
          title="Elective basket — all options run at the same time. Click to see valid slots."
        >
          <div className="b-subject">Elective — choose one</div>
          <ul className="opt-list">
            {group.items.map((a) => (
              <li key={a.id}>
                <b>{a.subject}</b>{' '}
                <span className="faint">
                  ({a.room_id} · {a.faculty_name})
                </span>
              </li>
            ))}
          </ul>
          <div className="b-foot">
            <span className="b-tag">Elective basket</span>
          </div>
        </div>
      );
    }

    return (
      <div
        className={`block ${kindClass} ${selected ? 'selected' : ''}`}
        draggable={draggable}
        onDragStart={(e) => handleDragStart(e, group)}
        onDragEnd={handleDragEnd}
        onClick={selectable ? () => onSelect?.(primary) : undefined}
        onKeyDown={
          selectable ? (e) => activateOnKey(e, () => onSelect?.(primary)) : undefined
        }
        role={selectable ? 'button' : undefined}
        tabIndex={selectable ? 0 : undefined}
        aria-pressed={selectable ? selected : undefined}
        title={`${primary.subject} — ${primary.faculty_name ?? ''} (${primary.id})${
          primary.source === 'fixed' ? ' · fixed, not editable' : ''
        }`}
      >
        <div className="b-subject">{primary.subject}</div>
        <div className="b-meta">
          {primary.batch ? `Batch ${primary.batch} · ` : ''}
          {primary.faculty_name}
        </div>
        <div className="b-meta b-room">
          <Icon name="mapPin" size={11} /> {primary.room_id}
        </div>
        <div className="b-foot">
          <span className="b-tag">
            {primary.source === 'fixed' && <Icon name="lock" size={10} />}
            {kindLabel(primary.kind)}
          </span>
          {primary.duration > 1 && <span className="b-dur">{primary.duration} periods</span>}
        </div>
      </div>
    );
  }

  return (
    <div className="tt-wrap">
      <table className="tt">
        <caption className="sr-only">
          Weekly timetable — {days.length} days, {periods.length} periods per day
        </caption>
        <thead>
          <tr>
            <th className="tt-corner">Period</th>
            {days.map((d) => (
              <th key={d}>{d}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {periods.map((p) => {
            const row = [];
            if (p === lunchAfter + 1) {
              row.push(
                <tr key="lunch">
                  <td className="tt-lunch" colSpan={days.length + 1}>
                    Lunch break · {lunchLabel}
                  </td>
                </tr>,
              );
            }
            row.push(
              <tr key={p}>
                <td className="tt-period">
                  <b>{p}</b>
                  {periodTime(dataset, p)}
                </td>
                {days.map((day) => {
                  const key = `${day}|${p}`;
                  if (covered.has(key)) return null;
                  const group = cells.get(key);
                  if (group) {
                    const span = spanFor(group.period, group.duration, periods.length, lunchAfter);
                    return (
                      <td key={key} rowSpan={span} className="tt-cell tt-filled">
                        {renderBlock(group)}
                      </td>
                    );
                  }
                  const canDrop = editable && !!dragItem && !busy;
                  const feasible = editable && !busy && !!feasibleSlots?.has(key);
                  const clickable = feasible && !dragItem && !!onPickSlot;
                  return (
                    <td
                      key={key}
                      className={`tt-cell tt-empty ${canDrop ? 'drop-ok' : ''} ${
                        dragOver === key ? 'drag-over' : ''
                      } ${feasible ? 'can-go' : ''}`}
                      onDragOver={(e) => handleDragOver(e, key)}
                      onDragLeave={() => setDragOver((k) => (k === key ? null : k))}
                      onDrop={(e) => handleDrop(e, day, p)}
                      onClick={clickable ? () => onPickSlot?.(day, p) : undefined}
                      onKeyDown={
                        clickable
                          ? (e) => activateOnKey(e, () => onPickSlot?.(day, p))
                          : undefined
                      }
                      role={clickable ? 'button' : undefined}
                      tabIndex={clickable ? 0 : undefined}
                      aria-label={clickable ? `Move selected class to ${day} period ${p}` : undefined}
                      title={clickable ? `Move here — ${day}, period ${p}` : undefined}
                    >
                      {feasible ? (
                        <Icon name="check" size={18} />
                      ) : canDrop ? (
                        '+'
                      ) : (
                        ''
                      )}
                    </td>
                  );
                })}
              </tr>,
            );
            return row;
          })}
        </tbody>
      </table>
    </div>
  );
}
