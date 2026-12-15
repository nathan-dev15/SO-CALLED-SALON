import {screenTitle} from '../../../lib/titles';
import {ManagementPage} from '../../../features/management/page';
export const generateMetadata=screenTitle('reports');
export default async function Page({searchParams}:{searchParams:Promise<Record<string,string|string[]|undefined>>}){return <ManagementPage role="SUPER_ADMIN" slug="reports" query={await searchParams}/>;}
