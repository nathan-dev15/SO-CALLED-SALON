import {screenTitle} from '../../../lib/titles';
import {ManagementPage} from '../../../features/management/page';
export const generateMetadata=screenTitle('STYLIST','availability');
export default async function Page({searchParams}:{searchParams:Promise<Record<string,string|string[]|undefined>>}){return <ManagementPage role="STYLIST" slug="availability" query={await searchParams}/>;}
