import {redirect} from 'next/navigation';

// The owner's calendar has a stylist filter, so this address only forwards.
export default function Page(){redirect('/partner/calendar');}
