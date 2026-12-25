/**
 * The eight screen states, implemented once.
 *
 * Both developer briefs require every screen that calls the API to handle: first load,
 * refreshing, empty, success, API error, offline, permission denied and expired session.
 * Implementing that here means it is written once and tested once by Sneha, instead of
 * eight times each by two people — and it means the states look the same in the customer
 * app and the partner app.
 *
 * A screen that renders a bare spinner instead of this is a review rejection.
 */

import type { UseQueryResult } from '@tanstack/react-query';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import type { ApiError } from '@/lib/api/errors';
import { isApiError, isRetryable, messageFor } from '@/lib/api/errors';
import { useTourAnchor } from '@/lib/tour/anchors';
import { themeFor } from '@/ui/theme';
import type { BaseProps, RenderData } from '@/ui/types';

import { Button } from './Button';
import { useAppColorScheme } from './useAppColorScheme';

export interface QueryViewProps<T> extends BaseProps {
  readonly query: UseQueryResult<T, ApiError>;
  /** Called only when the query succeeded. */
  readonly children: RenderData<T>;
  /** Return true to render `emptyState` instead of `children`. */
  readonly isEmpty?: (data: T) => boolean;
  readonly emptyState?: React.ReactNode;
  /** Shown on first load only. A refetch keeps the previous content. */
  readonly skeleton?: React.ReactNode;
}

export function QueryView<T>({
  query,
  children,
  isEmpty,
  emptyState,
  skeleton,
  testID,
  accessibilityLabel,
  style,
  tourId,
}: QueryViewProps<T>) {
  const theme = themeFor(useAppColorScheme());
  const anchorRef = useTourAnchor(tourId);

  const container = (content: React.ReactNode) => (
    <View
      ref={anchorRef}
      testID={testID}
      accessibilityLabel={accessibilityLabel}
      style={[styles.container, style]}
    >
      {content}
    </View>
  );

  // -- first load ----------------------------------------------------------
  if (query.isPending) {
    return container(
      skeleton ?? (
        <View style={styles.centre} accessibilityRole="progressbar" accessibilityLabel="Loading">
          <ActivityIndicator color={theme.colors.text} />
        </View>
      ),
    );
  }

  // -- failure -------------------------------------------------------------
  if (query.isError) {
    const error: ApiError = isApiError(query.error)
      ? query.error
      : { kind: 'decode', issues: ['an unexpected error reached the screen'] };

    // An expired session is the shell's business: it signs out and routes to sign-in. The
    // screen says so plainly and offers no retry, because retrying cannot help.
    if (error.kind === 'unauthorized') {
      return container(
        <Message
          title="Please sign in again"
          body={messageFor(error)}
          colour={theme.colors.textMuted}
          textColour={theme.colors.text}
        />,
      );
    }

    if (error.kind === 'forbidden') {
      return container(
        <Message
          title="Not available on this account"
          body={messageFor(error)}
          colour={theme.colors.textMuted}
          textColour={theme.colors.text}
        />,
      );
    }

    const title =
      error.kind === 'offline'
        ? 'You are offline'
        : error.kind === 'notFound'
          ? 'Not found'
          : 'Something went wrong';

    return container(
      <Message
        title={title}
        body={messageFor(error)}
        colour={theme.colors.textMuted}
        textColour={theme.colors.text}
        action={
          isRetryable(error) ? (
            <Button
              label="Try again"
              onPress={() => {
                void query.refetch();
              }}
              variant="secondary"
              testID="query-view-retry"
            />
          ) : undefined
        }
      />,
    );
  }

  // -- empty ---------------------------------------------------------------
  if (isEmpty?.(query.data) === true) {
    return container(
      emptyState ?? (
        <Message
          title="Nothing here yet"
          colour={theme.colors.textMuted}
          textColour={theme.colors.text}
        />
      ),
    );
  }

  // -- success, with a refreshing bar over the existing content ------------
  return container(
    <>
      {query.isFetching ? (
        <View
          testID="query-view-refreshing"
          accessibilityRole="progressbar"
          accessibilityLabel="Refreshing"
          style={styles.refreshing}
        >
          <ActivityIndicator size="small" color={theme.colors.text} />
        </View>
      ) : null}
      {children(query.data)}
    </>,
  );
}

function Message({
  title,
  body,
  action,
  colour,
  textColour,
}: {
  readonly title: string;
  readonly body?: string;
  readonly action?: React.ReactNode;
  readonly colour: string;
  readonly textColour: string;
}) {
  return (
    <View style={styles.centre} accessibilityRole="summary">
      <Text style={[styles.title, { color: textColour }]}>{title}</Text>
      {body === undefined ? null : <Text style={[styles.body, { color: colour }]}>{body}</Text>}
      {action === undefined ? null : <View style={styles.action}>{action}</View>}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1 },
  centre: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24, gap: 8 },
  title: { fontSize: 18, fontWeight: '600', textAlign: 'center' },
  body: { fontSize: 16, textAlign: 'center' },
  action: { marginTop: 16 },
  refreshing: { paddingVertical: 8, alignItems: 'center' },
});
