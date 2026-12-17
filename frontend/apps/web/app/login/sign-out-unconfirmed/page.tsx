import Link from 'next/link';
export const metadata={title:'Sign-out not confirmed',robots:{index:false,follow:false}};
// Shown to every web role, so the wording and the link are role neutral.
export default function Page(){return <main className="mx-auto max-w-md p-8"><h1 className="mb-4 text-3xl font-bold">Sign-out not confirmed</h1><p className="mb-4">You are signed out on this device, but the server did not confirm that your session ended. It can stay active on the server for up to one hour.</p><Link className="tap underline" href="/">Home</Link></main>}
