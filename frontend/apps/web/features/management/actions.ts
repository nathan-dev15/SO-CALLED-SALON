'use server';
import {revalidatePath} from 'next/cache';import {deactivate,resendInvitation,saveModule,updateAppointmentStatus} from './repository';
export async function mutate(role:string,slug:string,id:string|undefined,_previous:string,form:FormData){const result=await saveModule(role,slug,id,form);if(result==='Saved.')revalidatePath(role==='SUPER_ADMIN'?'/dashboard':role==='TENANT_ADMIN'?'/partner':'/stylist','layout');return result;}

export async function deactivateStylist(id: string) {
  const result = await deactivate(id);
  if (result === 'Stylist deactivated.') revalidatePath('/partner/stylists');
  return result;
}

export async function resendStylistInvitation(id: string) {
  return resendInvitation(id);
}

export async function markAppointmentStatus(id: string, status: 'completed' | 'no_show') {
  const result = await updateAppointmentStatus(id, status);
  if (result === 'Marked as completed.' || result === 'Marked as no-show.') {
    revalidatePath('/partner/appointments');
  }
  return result;
}
