'use client';
import {useActionState} from 'react';
export type RecordRow={id:string;values:Record<string,string|number|boolean|null>};
export type Field={name:string;type:string};
export type Mutation=(previous:string,form:FormData)=>Promise<string>;
export function RecordEditor({fields,action,row}:{fields:Field[];action:Mutation;row?:RecordRow}){const [message,submit,pending]=useActionState(action,'');return <form action={submit} className="grid gap-2 rounded-xl border p-4"><h3 className="font-bold">{row?'Edit record':'Add record'}</h3>{fields.map(f=><label key={f.name} className="grid gap-1 text-sm">{f.name.replaceAll('_',' ')}<input className="rounded border p-2" name={f.name} type={f.type} step={f.type==='number'?'any':undefined} required defaultValue={String(row?.values[f.name]??'')}/></label>)}<button disabled={pending} className="rounded bg-[#d9f76e] p-2 font-bold">{pending?'Saving…':'Save'}</button><p role="status">{message}</p></form>}
export function RecordsTable({rows}:{rows:RecordRow[]}){const keys=[...new Set(rows.flatMap(r=>Object.keys(r.values)))];return rows.length===0?<p>No records found.</p>:<div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr>{keys.map(k=><th key={k} className="border-b p-3">{k.replaceAll('_',' ')}</th>)}</tr></thead><tbody>{rows.map(r=><tr key={r.id}>{keys.map(k=><td key={k} className="border-b p-3">{String(r.values[k]??'—')}</td>)}</tr>)}</tbody></table></div>}

