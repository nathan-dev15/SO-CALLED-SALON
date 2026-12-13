import 'server-only';
import {timingSafeEqual} from 'node:crypto';
export function validEntry(entry:string){const secret=process.env.ADMIN_ENTRY_TOKEN;return !!secret&&/^[a-f0-9]{64}$/.test(secret)&&/^[a-f0-9]{64}$/.test(entry)&&timingSafeEqual(Buffer.from(entry),Buffer.from(secret));}
