import {notFound} from 'next/navigation';
import {validEntry} from '../../lib/entry';
import {LoginForm} from '../../components/login-form';
import styles from '../../components/login-form.module.css';
export const dynamic='force-dynamic';
export async function generateMetadata({params}:{params:Promise<{entry:string}>}){return validEntry((await params).entry)?{title:'Administration sign in'}:{};}
export default async function Page({params}:{params:Promise<{entry:string}>}){
 const {entry}=await params;
 if(!validEntry(entry))notFound();
 return <div className={styles.page}>
  <header className={styles.bar}>
   <svg className={styles.icon} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" aria-hidden="true"><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>
   <span>SO-CALLED platform console</span><b className={styles.restricted}>Restricted</b>
  </header>
  <main className={styles.main}>
   <LoginForm role="SUPER_ADMIN" entry={entry}/>
   <p className={styles.foot}>Customer, salon and stylist accounts cannot log in here.</p>
  </main>
 </div>;
}
