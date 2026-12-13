'use server';
import {revalidatePath} from 'next/cache';import {saveModule} from './repository';
export async function mutate(role:string,slug:string,id:string|undefined,_previous:string,form:FormData){const result=await saveModule(role,slug,id,form);if(result==='Saved.')revalidatePath(role==='SUPER_ADMIN'?'/dashboard':role==='TENANT_ADMIN'?'/partner':'/stylist','layout');return result;}

