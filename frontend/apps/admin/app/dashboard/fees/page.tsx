import {screenTitle} from '../../../lib/titles';
import {ManagementPage} from '../../../features/management/page';
export const generateMetadata=screenTitle('fees');
export default async function Page({searchParams}:{searchParams:Promise<Record<string,string|string[]|undefined>>}){return <ManagementPage role="SUPER_ADMIN" slug="fees" query={await searchParams}/>;}
