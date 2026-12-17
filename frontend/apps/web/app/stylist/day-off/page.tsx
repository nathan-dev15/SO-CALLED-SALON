import {DayOffPage} from '../../../features/management/day-off-page';
export const metadata={title:'Day off'};
export default async function Page({searchParams}:{searchParams:Promise<Record<string,string|string[]|undefined>>}){return <DayOffPage role="STYLIST" query={await searchParams}/>;}
