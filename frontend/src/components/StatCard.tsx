import type { ReactNode } from 'react';
import { Icon, type IconName } from './Icons';

export type StatTone = 'blue' | 'violet' | 'green' | 'amber' | 'rose' | 'slate';

interface Props {
  icon: IconName;
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: StatTone;
}

export default function StatCard({ icon, label, value, hint, tone = 'blue' }: Props) {
  return (
    <div className={`stat-card tone-${tone}`}>
      <span className="stat-icon" aria-hidden>
        <Icon name={icon} size={18} />
      </span>
      <div className="stat-body">
        <div className="value">{value}</div>
        <div className="label">{label}</div>
        {hint && <div className="hint">{hint}</div>}
      </div>
    </div>
  );
}
