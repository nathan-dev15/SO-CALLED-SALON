import {PartnerPage} from '../../../../features/partner/page';
export default async function Page({searchParams}:{searchParams:Promise<Record<string,string|string[]|undefined>>}){return <PartnerPage slug="staff" query={await searchParams}/>;}
