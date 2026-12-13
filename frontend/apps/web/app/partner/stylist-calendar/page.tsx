import {ManagementPage} from '../../../features/management/page';
export default async function Page({searchParams}:{searchParams:Promise<Record<string,string|string[]|undefined>>}){return <ManagementPage role="TENANT_ADMIN" slug="stylist-calendar" query={await searchParams}/>;}
