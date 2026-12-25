import {customerTitle} from '../../../lib/titles';
import {request} from '../../../features/booking/repository';import {profile} from '../../../features/booking/model';import {ProfileForm} from '../../../features/booking/profile-form';import {DeleteAccountPanel} from '../../../features/account/delete-account-panel';import {requireCustomer} from '../../../lib/session';import {listUploads} from '../../../features/uploads/actions';import {FilesPanel} from '../../../features/uploads/files-panel';
export const generateMetadata=customerTitle('My profile');
export default async function Page(){
  await requireCustomer();
  const r=await request('CUSTOMER_PROFILE_PATH',profile,undefined,'GET');
  // File storage is optional: the backend answers 503 until a bucket is configured. A profile page
  // should not carry an error for a feature that is simply off, so the panel appears only on success.
  const files=await listUploads();
  return <>
    <h1 className="mb-6 text-3xl font-bold">My profile</h1>
    {r.ok?<ProfileForm values={r.data}/>:<p>{r.error}</p>}
    {files.ok&&<FilesPanel initial={files.data.items}/>}
    <DeleteAccountPanel kind="CUSTOMER"/>
  </>;
}
