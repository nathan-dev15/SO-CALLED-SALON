import {screenTitle} from '../../../../lib/titles';
import {PartnerPage} from '../../../../features/partner/page';
export const generateMetadata=screenTitle('TENANT_ADMIN','services');
export default async function Page({searchParams}:{searchParams:Promise<Record<string,string|string[]|undefined>>}){return <PartnerPage slug="services" query={await searchParams}/>;}
