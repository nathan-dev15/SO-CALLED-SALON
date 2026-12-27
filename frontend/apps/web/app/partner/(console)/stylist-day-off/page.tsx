import {screenTitle} from '../../../../lib/titles';
import {PartnerDayOff} from '../../../../features/partner/day-off';
export const generateMetadata=screenTitle('TENANT_ADMIN','stylist-day-off');
export default async function Page({searchParams}:{searchParams:Promise<Record<string,string|string[]|undefined>>}){return <PartnerDayOff query={await searchParams}/>;}
