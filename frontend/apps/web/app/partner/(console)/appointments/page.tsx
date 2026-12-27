import {screenTitle} from '../../../../lib/titles';
import {PartnerPage} from '../../../../features/partner/page';
export const generateMetadata=screenTitle('TENANT_ADMIN','appointments');
export default async function Page({searchParams}:{searchParams:Promise<Record<string,string|string[]|undefined>>}){return <PartnerPage slug="appointments" query={await searchParams}/>;}
