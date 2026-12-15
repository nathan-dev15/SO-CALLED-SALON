import {LoginForm} from '../../../components/login-form';
export const metadata={title:'Stylist sign in'};
export default function Page(){return <main className="mx-auto max-w-md p-8"><a className="tap" href="/">Home</a><h1 className="my-6 text-3xl font-bold">Stylist sign in</h1><LoginForm role="STYLIST"/></main>}