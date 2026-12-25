import type { ReactNode } from 'react';
import { Icon, type IconName } from './Icons';

interface Props {
  eyebrow: string;
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  icon?: IconName;
}

export default function PageHeader({ eyebrow, title, description, actions, icon }: Props) {
  return (
    <header className="page-head">
      <div className="page-head-copy">
        {icon && (
          <span className="head-icon" aria-hidden>
            <Icon name={icon} size={20} />
          </span>
        )}
        <div>
          <div className="eyebrow">{eyebrow}</div>
          <h1>{title}</h1>
          {description && <p>{description}</p>}
        </div>
      </div>
      {actions && <div className="page-head-actions">{actions}</div>}
    </header>
  );
}
