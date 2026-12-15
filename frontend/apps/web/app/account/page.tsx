import {customerTitle} from '../../lib/titles';
import Link from 'next/link';import {requireCustomer} from '../../lib/session';
export const generateMetadata=customerTitle('Customer dashboard');
export default async function Page(){await requireCustomer();return <><h1 className="text-3xl font-bold">Customer dashboard</h1><p className="my-4">Discover services and manage your appointments.</p><Link className="tap rounded-xl bg-[#d9f76e] p-3 font-bold" href="/discover">Find a salon</Link></>}
