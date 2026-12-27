import type {ReactNode} from 'react';
export function ButtonLink({href,children}:{href:string;children:ReactNode}){return <a href={href} className='inline-flex rounded-full bg-[#d9f76e] px-6 py-3 font-bold text-[#20231f]'>{children}</a>}
export function Panel({title,children}:{title:string;children:ReactNode}){return <section className='rounded-2xl border border-black/10 bg-white p-6'><h2 className='text-xl font-bold'>{title}</h2><div className='mt-3'>{children}</div></section>}

export function DashboardShell({title,name,items,signOut,children}:{title:string;name?:string;items:{href:string;label:string}[];signOut:()=>Promise<void>;children:ReactNode}){return <div className="min-h-screen md:grid md:grid-cols-[240px_1fr]"><aside className="min-w-0 bg-[#20231f] p-5 text-white max-md:flex max-md:flex-wrap max-md:items-center max-md:justify-between max-md:gap-3 max-md:p-4"><h2 className="font-bold text-[#d9f76e]">{title}</h2><nav aria-label={title} className="my-6 grid gap-3 max-lg:gap-1 max-md:order-last max-md:my-0 max-md:flex max-md:w-full max-md:flex-wrap max-md:gap-2">{items.map(item=><a key={item.href} href={item.href} className="max-lg:flex max-lg:min-h-11 max-lg:items-center max-md:rounded-full max-md:border max-md:border-white/30 max-md:px-4">{item.label}</a>)}</nav><form action={signOut}><button className="rounded border p-2">Sign out</button></form></aside><main className="min-w-0 p-6 max-md:p-4"><header className="mb-6 border-b pb-3">{name||title}</header>{children}</main></div>}

export {RecordEditor} from "./management";
export type {Field,Mutation,RecordRow} from "./management";
export {DataTable,RecordsTable} from "./table";
export type {Column} from "./table";
export {StatusBadge} from "./badge";
export type {Tone} from "./badge";
export {EmptyState} from "./empty";
export {Skeleton} from "./skeleton";
export {Metric} from "./metric";
export {Drawer} from "./drawer";
export {ConfirmAction} from "./confirm";
export type {ActionResult,ConfirmMutation} from "./confirm";
export {BarChart,Sparkline} from "./chart";export type {Point} from "./chart";
export {BLANK,istDate,istDateTime,money,termLabel,termMonths} from "./format";
export * from "./icons";
