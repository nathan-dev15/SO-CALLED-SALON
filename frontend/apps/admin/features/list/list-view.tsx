'use client';
import {usePathname, useRouter} from 'next/navigation';
import type {ComponentProps} from 'react';
import {ListView as SharedListView} from '@salon/ui/list/list-view';
export type {Column} from '@salon/ui/list/list-view';

/** The shared list, kept in the address bar of this page. */
export function ListView(props: Omit<ComponentProps<typeof SharedListView>, 'navigate'>) {
  const router = useRouter();
  const pathname = usePathname();
  return <SharedListView {...props} navigate={(search, history) => router[history](pathname + search, {scroll: false})} />;
}
