import {PasswordChangedNote} from '../../../features/account/password-changed-note';
import {LoginForm} from '../../../components/login-form';
export const metadata={title:'Salon owner sign in'};
export default function Page(){return <main className="mx-auto max-w-md p-8"><a className="tap" href="/">Home</a><h1 className="my-6 text-3xl font-bold">Salon owner sign in</h1><PasswordChangedNote/><LoginForm role="TENANT_ADMIN"/></main>}