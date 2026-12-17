import {bookingTitle} from '../../lib/titles';
import {notFound} from 'next/navigation';import {LoginForm} from '../../components/login-form';import {bookingEnabled} from '../../features/marketplace/flags';
export const generateMetadata=bookingTitle('Customer sign in');
export default function Page(){if(!bookingEnabled())notFound();return <main className="mx-auto max-w-md p-8"><a className="tap" href="/">Home</a><h1 className="my-6 text-3xl font-bold">Customer sign in</h1><LoginForm role="CUSTOMER"/><a className="tap" href="/register">Create account</a><a className="tap block" href="/verify-email/resend">Verification email not received?</a></main>}
