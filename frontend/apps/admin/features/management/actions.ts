'use server';
import {revalidatePath} from 'next/cache';import {z} from 'zod';import {moduleFor} from './config';import {saveModule} from './repository';
const recordId=z.string().regex(/^[A-Za-z0-9_-]{1,64}$/).optional();
export async function mutate(role:string,slug:string,id:string|undefined,_previous:string,form:FormData){
 // Every argument comes from the browser. saveModule then checks that the role matches the session.
 if(typeof role!=='string'||typeof slug!=='string'||!moduleFor(role,slug)||!recordId.safeParse(id).success||!(form instanceof FormData))return 'Invalid request.';
 const result=await saveModule(role,slug,id,form);if(result==='Saved.')revalidatePath('/dashboard','layout');
 return result;
}
