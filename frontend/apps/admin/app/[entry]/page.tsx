import {notFound} from 'next/navigation';import {validEntry} from '../../lib/entry';import {LoginForm} from '../../components/login-form';
export const dynamic='force-dynamic';
export async function generateMetadata({params}:{params:Promise<{entry:string}>}){return validEntry((await params).entry)?{title:'Administration sign in'}:{};}
export default async function Page({params}:{params:Promise<{entry:string}>}){const {entry}=await params;if(!validEntry(entry))notFound();return <main className="mx-auto max-w-md p-8"><h1 className="mb-6 text-3xl font-bold">Administration sign in</h1><LoginForm role="SUPER_ADMIN" entry={entry}/></main>}
