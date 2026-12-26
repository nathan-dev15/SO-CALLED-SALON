import {screenTitle} from '../../../../lib/titles';
import {CreateTenantPage} from '../../../../features/salons/create-page';
export const generateMetadata=screenTitle('tenants');
export default function Page(){return <CreateTenantPage/>;}
