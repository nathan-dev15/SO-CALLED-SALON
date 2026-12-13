import {ManagementPage} from '../../../features/management/page';
export default async function Page({searchParams}:{searchParams:Promise<Record<string,string|string[]|undefined>>}){return <ManagementPage role="SUPER_ADMIN" slug="categories" query={await searchParams}/>;}
