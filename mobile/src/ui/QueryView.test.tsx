/**
 * QueryView implements the screen states once, so this drives each documented branch from a
 * fake query result: first load, refreshing-over-content, empty, success, a retryable API
 * error (with its retry), permission denied (403) and session ended (401).
 *
 * The states are faked rather than produced by a real query on purpose: QueryView's job is
 * to map a `UseQueryResult` onto a view, and that mapping is what must not drift.
 *
 * `render` is async in @testing-library/react-native v14 (it awaits the test renderer's act),
 * so every test awaits it and reads the queries off the returned result.
 */

import type { UseQueryResult } from '@tanstack/react-query';
import { fireEvent, render } from '@testing-library/react-native';
import { Text } from 'react-native';

import type { ApiError } from '@/lib/api/errors';
import { messageFor } from '@/lib/api/errors';

import { QueryView } from './QueryView';

type Result = UseQueryResult<string, ApiError>;

function fakeResult(overrides: Partial<Result> & { refetch?: jest.Mock }): Result {
  return {
    isPending: false,
    isError: false,
    isFetching: false,
    data: undefined,
    error: null,
    refetch: overrides.refetch ?? jest.fn().mockResolvedValue(undefined),
    ...overrides,
  } as unknown as Result;
}

function renderView(query: Result, extra?: { isEmpty?: (d: string) => boolean; emptyState?: React.ReactNode }) {
  return render(
    <QueryView<string> query={query} isEmpty={extra?.isEmpty} emptyState={extra?.emptyState}>
      {(data) => <Text>{data}</Text>}
    </QueryView>,
  );
}

describe('QueryView', () => {
  it('shows a loading indicator on first load', async () => {
    const view = await renderView(fakeResult({ isPending: true, isFetching: true }));
    expect(view.getByLabelText('Loading')).toBeTruthy();
  });

  it('renders the children on success', async () => {
    const view = await renderView(fakeResult({ data: 'the salons' }));
    expect(view.getByText('the salons')).toBeTruthy();
  });

  it('keeps content and shows a refreshing bar on a background refetch', async () => {
    const view = await renderView(fakeResult({ data: 'the salons', isFetching: true }));
    expect(view.getByText('the salons')).toBeTruthy();
    expect(view.getByTestId('query-view-refreshing')).toBeTruthy();
  });

  it('renders the empty state when isEmpty returns true', async () => {
    const view = await renderView(fakeResult({ data: 'ignored' }), {
      isEmpty: () => true,
      emptyState: <Text>Nothing to show</Text>,
    });
    expect(view.getByText('Nothing to show')).toBeTruthy();
    expect(view.queryByText('ignored')).toBeNull();
  });

  it('shows a retry for a retryable API error and refetches when it is pressed', async () => {
    const refetch = jest.fn().mockResolvedValue(undefined);
    const error: ApiError = { kind: 'network' };
    const view = await renderView(fakeResult({ isError: true, error, refetch }));

    expect(view.getByText(messageFor(error))).toBeTruthy();
    fireEvent.press(view.getByTestId('query-view-retry'));
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it('shows the permission-denied state with no retry on a 403', async () => {
    const error: ApiError = { kind: 'forbidden', message: 'Not allowed', requestId: 'r-1' };
    const view = await renderView(fakeResult({ isError: true, error }));

    expect(view.getByText('Not available on this account')).toBeTruthy();
    expect(view.queryByTestId('query-view-retry')).toBeNull();
  });

  it('shows the session-ended state with no retry on a 401', async () => {
    const error: ApiError = { kind: 'unauthorized', message: 'Session ended', requestId: 'r-2' };
    const view = await renderView(fakeResult({ isError: true, error }));

    expect(view.getByText('Please sign in again')).toBeTruthy();
    expect(view.queryByTestId('query-view-retry')).toBeNull();
  });
});
