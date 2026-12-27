import {screenTitle} from '../../../lib/titles';
import {ManagementPage} from '../../../features/management/page';
export const generateMetadata=screenTitle('notifications');
export default async function Page({searchParams}:{searchParams:Promise<Record<string,string|string[]|undefined>>}){return <ManagementPage role="SUPER_ADMIN" slug="notifications" query={await searchParams}/>;}
