import {customerTitle} from '../../../lib/titles';
import {request} from '../../../features/booking/repository';import {profile} from '../../../features/booking/model';import {ProfileForm} from '../../../features/booking/profile-form';import {DeleteAccountPanel} from '../../../features/account/delete-account-panel';import {requireCustomer} from '../../../lib/session';
export const generateMetadata=customerTitle('My profile');
export default async function Page(){await requireCustomer();const r=await request('CUSTOMER_PROFILE_PATH',profile,undefined,'GET');return <><h1 className="mb-6 text-3xl font-bold">My profile</h1>{r.ok?<ProfileForm values={r.data}/>:<p>{r.error}</p>}<DeleteAccountPanel kind="CUSTOMER"/></>}
