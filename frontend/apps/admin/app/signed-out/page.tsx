export const metadata={title:'Signed out',robots:{index:false,follow:false}};
// Public page, so it must not link to or reveal the private sign-in address.
export default function Page(){return <main className="mx-auto max-w-md p-8"><h1 className="mb-4 text-3xl font-bold">Signed out</h1><p>Your session has ended. To sign in again, use your private sign-in address.</p></main>}
