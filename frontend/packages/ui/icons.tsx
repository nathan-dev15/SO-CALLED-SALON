import type {ReactNode} from 'react';
/**
 * The whole icon set, drawn inline. No icon font (blocked by `font-src 'self'`) and no icon package (the
 * project adds no runtime dependency). Each icon is decorative: `aria-hidden`, so the button or link beside it
 * carries the name. Colour follows the text (`stroke="currentColor"`), size follows the Tailwind classes —
 * `className` replaces the default 19px square the prototype uses for `.icon`.
 */
export type IconProps = {className?: string};
const icon = (children: ReactNode) =>
  function Icon({className = 'h-[19px] w-[19px]'}: IconProps) {
    return <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">{children}</svg>;
  };

export const DashboardIcon = icon(<><rect x="3" y="3" width="7" height="8" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="11" width="7" height="10" rx="1.5" /></>);
export const SalonIcon = icon(<><path d="M3.5 9 5 4h14l1.5 5" /><path d="M4.5 9v10.5a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1V9" /><path d="M9.5 20.5V14h5v6.5" /></>);
export const UsersIcon = icon(<><circle cx="9" cy="8" r="3.2" /><path d="M3.5 20a5.5 5.5 0 0 1 11 0" /><path d="M16 5.3a3.2 3.2 0 0 1 0 6.1" /><path d="M17.5 14.4A5.5 5.5 0 0 1 20.5 19" /></>);
export const StylistIcon = icon(<><circle cx="6.5" cy="18" r="2.5" /><circle cx="17.5" cy="18" r="2.5" /><path d="M8.3 16.2 19 4" /><path d="M15.7 16.2 5 4" /></>);
export const CalendarIcon = icon(<><rect x="3.5" y="5" width="17" height="15.5" rx="2" /><path d="M8 3v4M16 3v4M3.5 10h17" /></>);
export const PlanIcon = icon(<><rect x="2.5" y="5.5" width="19" height="13" rx="2.5" /><path d="M2.5 10h19" /><path d="M6 14.5h4" /></>);
export const SubscriptionIcon = icon(<><path d="M20 11a8 8 0 0 0-13.8-5.3L3.5 8.2" /><path d="M4 13a8 8 0 0 0 13.8 5.3l2.7-2.5" /><path d="M3.5 4.5v3.8h3.8M20.5 19.5v-3.8h-3.8" /></>);
export const CategoryIcon = icon(<><path d="M11.2 3.2H19a1.8 1.8 0 0 1 1.8 1.8v7.8a1.8 1.8 0 0 1-.53 1.27l-6.2 6.2a1.8 1.8 0 0 1-2.55 0l-7.03-7.03a1.8 1.8 0 0 1 0-2.55l6.2-6.2a1.8 1.8 0 0 1 1.27-.53Z" /><circle cx="16.3" cy="7.7" r="1.3" /></>);
export const AuditIcon = icon(<><path d="M12 3 5 5.6v5.8c0 4.2 2.9 7.9 7 9.1 4.1-1.2 7-4.9 7-9.1V5.6L12 3Z" /><path d="m9 12 2.2 2.3L15.3 10" /></>);
export const ReportIcon = icon(<><path d="M4 20h16" /><rect x="5.5" y="12" width="3.4" height="5.5" rx="1" /><rect x="10.8" y="8" width="3.4" height="9.5" rx="1" /><rect x="16.1" y="4.5" width="3.4" height="13" rx="1" /></>);
export const SettingsIcon = icon(<><circle cx="12" cy="12" r="3.2" /><path d="M12 2.5v2.8M12 18.7v2.8M21.5 12h-2.8M5.3 12H2.5M18.7 5.3l-2 2M7.3 16.7l-2 2M18.7 18.7l-2-2M7.3 7.3l-2-2" /></>);
export const FileIcon = icon(<><path d="M13.6 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8.4Z" /><path d="M13.6 3v5.4H19" /></>);
export const SessionIcon = icon(<><rect x="2.8" y="4.5" width="18.4" height="12" rx="2" /><path d="M8 20.5h8M12 16.5v4" /></>);
export const SearchIcon = icon(<><circle cx="10.8" cy="10.8" r="6.3" /><path d="m15.4 15.4 4.6 4.6" /></>);
export const FilterIcon = icon(<path d="M3.8 5h16.4l-6.4 7.6V19l-3.6 1.8v-8.2Z" />);
export const ChevronIcon = icon(<path d="m8 5 7 7-7 7" />);
export const ArrowIcon = icon(<><path d="M4 12h15" /><path d="m13 6 6 6-6 6" /></>);
export const CheckIcon = icon(<path d="m4.5 12.5 5 5 10-11" />);
export const WarningIcon = icon(<><path d="M10.3 4.1 2.6 17.4A1.9 1.9 0 0 0 4.3 20.3h15.4a1.9 1.9 0 0 0 1.7-2.9L13.7 4.1a1.9 1.9 0 0 0-3.4 0Z" /><path d="M12 9.5v4M12 16.8h.01" /></>);
export const CloseIcon = icon(<path d="M5.5 5.5l13 13M18.5 5.5l-13 13" />);
export const MenuIcon = icon(<path d="M3.5 7h17M3.5 12h17M3.5 17h17" />);
export const QueueIcon = icon(<><path d="M4 6.5h16M4 12h16M4 17.5h10" /><circle cx="17.5" cy="17.5" r="2.2" /></>);
