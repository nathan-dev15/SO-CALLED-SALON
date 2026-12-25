/**
 * The app shell. Owned by Deepak; nobody else edits the route tree.
 *
 * M-C2a adds the role-gated groups — `(auth)`, `(customer)`, `(partner)` — chosen from the
 * role `GET /api/v1/session` returns, never from a UI choice. Until then this is the
 * minimum that proves the shell, the theme and the query client start.
 */

import { QueryClientProvider } from '@tanstack/react-query';
import { Stack } from 'expo-router';
import { useMemo } from 'react';
import { StatusBar } from 'expo-status-bar';

import { createQueryClient } from '@/lib/query/client';
import { themeFor } from '@/ui/theme';
import { useAppColorScheme } from '@/ui/useAppColorScheme';

export default function RootLayout() {
  const scheme = useAppColorScheme();
  const theme = themeFor(scheme);
  const queryClient = useMemo(() => createQueryClient(), []);

  return (
    <QueryClientProvider client={queryClient}>
      <StatusBar style={scheme === 'dark' ? 'light' : 'dark'} />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: theme.colors.background },
          headerTintColor: theme.colors.text,
          contentStyle: { backgroundColor: theme.colors.background },
        }}
      >
        <Stack.Screen name="index" options={{ title: 'SO-CALLED SALON' }} />
      </Stack>
    </QueryClientProvider>
  );
}
