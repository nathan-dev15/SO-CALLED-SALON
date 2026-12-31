'use client';
import {startTransition,useActionState,useEffect,useRef,type FormEvent} from 'react';
export type RecordRow={id:string;values:Record<string,string|number|boolean|null>};
/** `options` turns the field into a select limited to those values; `type` is then ignored. `defaultValue` is what the add form starts with; an edit form starts with the stored value. */
export type Field={name:string;type:string;options?:readonly string[];defaultValue?:string;/** The visible label; defaults to the name. */label?:string};
export type Mutation=(previous:string,form:FormData)=>Promise<string>;
/** The message a Mutation returns on success. */
const SAVED='Saved.';
const readable=(key:string)=>key.replaceAll('_',' ');
export function RecordEditor({fields,action,row,heading,onSaved}:{fields:Field[];action:Mutation;row?:RecordRow;heading?:string;onSaved?:()=>void}){
  const [message,submit,pending]=useActionState(action,'');
  const formRef=useRef<HTMLFormElement>(null);
  // React resets a form after its `action` runs, even when the save failed. Submitting from onSubmit avoids
  // that; `action` stays so the form still posts before hydration. Reset only once the save succeeded.
  // Set in the press itself: a second press in the same tick comes before the button is drawn disabled, and would be queued and sent too.
  const sending=useRef(false);
  useEffect(()=>{if(!pending)sending.current=false;},[pending]);
  const save=(event:FormEvent<HTMLFormElement>)=>{event.preventDefault();if(sending.current)return;sending.current=true;const data=new FormData(event.currentTarget);startTransition(()=>submit(data));};
  useEffect(()=>{if(!pending&&message===SAVED){formRef.current?.reset();onSaved?.();}},[pending,message,onSaved]);
  return <form ref={formRef} action={submit} onSubmit={save} className="grid gap-2 rounded-xl border p-4"><h3 className="ui-display text-base font-bold">{heading??(row?'Edit record':'Add record')}</h3>{fields.map(f=><label key={f.name} className="grid gap-1 text-sm">{f.label??readable(f.name)}<FieldControl field={f} value={row?String(row.values[f.name]??''):f.defaultValue??''}/></label>)}<button disabled={pending} className="rounded bg-[#d9f76e] p-2 font-bold">{pending?'Saving…':'Save'}</button>{/* A refusal may list what is in the way, one to a line. */}<p role="status" className="whitespace-pre-line">{message}</p></form>}
function FieldControl({field:{name,type,options},value}:{field:Field;value:string}){
  const shared={name,required:true,className:'rounded border p-2'};
  if(!options)return <input {...shared} type={type} step={type==='number'?'any':undefined} defaultValue={value}/>;
  // A stored value outside the list shows the placeholder, so it is never replaced without a choice.
  // The key remounts the select when the stored value changes; React does not update a select's default.
  // Keep `key` ahead of the spread: after it, Next's compiler emits code that raises React's key warning.
  return <select key={value} {...shared} defaultValue={options.includes(value)?value:''}><option value="" disabled>Select…</option>{options.map(option=><option key={option} value={option}>{readable(option)}</option>)}</select>}
// RecordsTable now lives in table.tsx, on top of DataTable. It is not re-exported from here: management.tsx is
// compiled on its own in management.warnings.test.tsx, where a runtime import of another .tsx file cannot load.

