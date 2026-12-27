import {screenTitle} from '../../../../lib/titles';
import {DayOffPage} from '../../../../features/management/day-off-page';
export const generateMetadata=screenTitle('TENANT_ADMIN','stylist-day-off');
export default async function Page({searchParams}:{searchParams:Promise<Record<string,string|string[]|undefined>>}){return <DayOffPage role="TENANT_ADMIN" query={await searchParams}/>;}
