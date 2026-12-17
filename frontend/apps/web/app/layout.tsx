import './globals.css';
import type {Metadata} from 'next';
import {connection} from 'next/server';
import type {ReactNode} from 'react';
import {Providers} from './providers';
export const metadata: Metadata = {title: {default: 'SO-CALLED SALON', template: '%s | SO-CALLED SALON'}};
// Every page renders per request: a prerendered page cannot carry the nonce from proxy.ts.
export default async function Layout({children}:{children:ReactNode}){await connection();return <html lang='en'><body><Providers>{children}</Providers></body></html>}
