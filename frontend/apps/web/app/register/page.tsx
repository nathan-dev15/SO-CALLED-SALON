import {bookingTitle} from '../../lib/titles';
import {ProfileForm} from '../../features/booking/profile-form';import Link from 'next/link';import {notFound} from 'next/navigation';import {bookingEnabled} from '../../features/marketplace/flags';
export const generateMetadata=bookingTitle('Create account');
export default function Page(){if(!bookingEnabled())notFound();return <main className="mx-auto max-w-lg p-6"><h1 className="mb-6 text-3xl font-bold">Create customer account</h1><ProfileForm register/><Link className="tap" href="/login">Already registered? Sign in</Link><Link className="tap block" href="/verify-email/resend">Did not get the verification email?</Link></main>}
