export const metadata={title:'Sign-out not confirmed',robots:{index:false,follow:false}};
// Public page, so it must not link to or reveal the private sign-in address.
export default function Page(){return <main className="mx-auto max-w-md p-8"><h1 className="mb-4 text-3xl font-bold">Sign-out not confirmed</h1><p>You are signed out on this device, but the server did not confirm that your session ended. It can stay active on the server for up to one hour. To sign in again, use your private sign-in address; if you suspect misuse, have an operator revoke your sessions.</p></main>}
