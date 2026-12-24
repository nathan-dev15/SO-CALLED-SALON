'use client';
import {startTransition,useActionState,useEffect,useRef,type FormEvent} from 'react';
export type RecordRow={id:string;values:Record<string,string|number|boolean|null>};
/** `options` turns the field into a select limited to those values; `type` is then ignored. `defaultValue` is what the add form starts with; an edit form starts with the stored value. */
export type Field={name:string;type:string;options?:readonly string[];defaultValue?:string};
export type Mutation=(previous:string,form:FormData)=>Promise<string>;
/** The message a Mutation returns on success. */
const SAVED='Saved.';
const readable=(key:string)=>key.replaceAll('_',' ');
export function RecordEditor({fields,action,row}:{fields:Field[];action:Mutation;row?:RecordRow}){
  const [message,submit,pending]=useActionState(action,'');
  const formRef=useRef<HTMLFormElement>(null);
  // React resets a form after its `action` runs, even when the save failed. Submitting from onSubmit avoids
  // that; `action` stays so the form still posts before hydration. Reset only once the save succeeded.
  const save=(event:FormEvent<HTMLFormElement>)=>{event.preventDefault();const data=new FormData(event.currentTarget);startTransition(()=>submit(data));};
  useEffect(()=>{if(!pending&&message===SAVED)formRef.current?.reset();},[pending,message]);
  return <form ref={formRef} action={submit} onSubmit={save} className="grid gap-2 rounded-xl border p-4"><h3 className="font-bold">{row?'Edit record':'Add record'}</h3>{fields.map(f=><label key={f.name} className="grid gap-1 text-sm">{readable(f.name)}<FieldControl field={f} value={row?String(row.values[f.name]??''):f.defaultValue??''}/></label>)}<button disabled={pending} className="rounded bg-[#d9f76e] p-2 font-bold">{pending?'Saving…':'Save'}</button><p role="status">{message}</p></form>}
function FieldControl({field:{name,type,options},value}:{field:Field;value:string}){
  const shared={name,required:true,className:'rounded border p-2'};
  if(!options)return <input {...shared} type={type} step={type==='number'?'any':undefined} defaultValue={value}/>;
  // A stored value outside the list shows the placeholder, so it is never replaced without a choice.
  // The key remounts the select when the stored value changes; React does not update a select's default.
  // Keep `key` ahead of the spread: after it, Next's compiler emits code that raises React's key warning.
  return <select key={value} {...shared} defaultValue={options.includes(value)?value:''}><option value="" disabled>Select…</option>{options.map(option=><option key={option} value={option}>{readable(option)}</option>)}</select>}
export function RecordsTable({rows}:{rows:RecordRow[]}){const keys=[...new Set(rows.flatMap(r=>Object.keys(r.values)))];return rows.length===0?<p>No records found.</p>:<div className="overflow-x-auto"><table className="records w-full text-left text-sm"><thead><tr>{keys.map(k=><th key={k} className="border-b p-3">{readable(k)}</th>)}</tr></thead><tbody>{rows.map(r=><tr key={r.id}>{keys.map(k=><td key={k} data-label={readable(k)} className="border-b p-3">{String(r.values[k]??'—')}</td>)}</tr>)}</tbody></table></div>}

