import type {ReactNode} from 'react';
export function ButtonLink({href,children}:{href:string;children:ReactNode}){return <a href={href} className='inline-flex rounded-full bg-[#d9f76e] px-6 py-3 font-bold text-[#20231f]'>{children}</a>}
export function Panel({title,children}:{title:string;children:ReactNode}){return <section className='rounded-2xl border border-black/10 bg-white p-6'><h2 className='text-xl font-bold'>{title}</h2><div className='mt-3'>{children}</div></section>}

export function DashboardShell({title,name,items,signOut,children}:{title:string;name?:string;items:{href:string;label:string}[];signOut:()=>Promise<void>;children:ReactNode}){return <div className="min-h-screen md:grid md:grid-cols-[240px_1fr]"><aside className="bg-[#20231f] p-5 text-white"><h2 className="font-bold text-[#d9f76e]">{title}</h2><nav className="my-6 grid gap-3">{items.map(item=><a key={item.href} href={item.href}>{item.label}</a>)}</nav><form action={signOut}><button className="rounded border p-2">Sign out</button></form></aside><main className="p-6"><header className="mb-6 border-b pb-3">{name||title}</header>{children}</main></div>}

export {RecordEditor,RecordsTable} from "./management";
