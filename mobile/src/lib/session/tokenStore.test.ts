/**
 * The token store is the only place a credential is written on the device, so its three
 * operations — save, read, clear — are tested directly against a mocked SecureStore.
 *
 * SecureStore is mocked with an in-memory map rather than hitting the Keychain/Keystore,
 * which is unavailable under Jest. The contract we assert is the module's, not Expo's.
 */

import * as SecureStore from 'expo-secure-store';

import { TOKEN_KEY, clearToken, readToken, saveToken } from './tokenStore';

jest.mock('expo-secure-store', () => {
  let store: Record<string, string> = {};
  return {
    setItemAsync: jest.fn(async (key: string, value: string) => {
      store[key] = value;
    }),
    getItemAsync: jest.fn(async (key: string) => (key in store ? store[key] : null)),
    deleteItemAsync: jest.fn(async (key: string) => {
      delete store[key];
    }),
    __reset: () => {
      store = {};
    },
  };
});

const mocked = SecureStore as unknown as {
  setItemAsync: jest.Mock;
  getItemAsync: jest.Mock;
  deleteItemAsync: jest.Mock;
  __reset: () => void;
};

beforeEach(() => {
  mocked.__reset();
  jest.clearAllMocks();
});

describe('the SecureStore token store', () => {
  it('reads null before anything is saved', async () => {
    await expect(readToken()).resolves.toBeNull();
  });

  it('saves a token and reads back exactly what was saved', async () => {
    await saveToken('opaque-bearer-abc123');

    expect(mocked.setItemAsync).toHaveBeenCalledWith(TOKEN_KEY, 'opaque-bearer-abc123');
    await expect(readToken()).resolves.toBe('opaque-bearer-abc123');
  });

  it('clears the token, after which a read is null again', async () => {
    await saveToken('opaque-bearer-abc123');
    await clearToken();

    expect(mocked.deleteItemAsync).toHaveBeenCalledWith(TOKEN_KEY);
    await expect(readToken()).resolves.toBeNull();
  });

  it('writes under exactly one key, so clearing is a complete sign-out of the credential', async () => {
    await saveToken('first');
    await saveToken('second');

    const keysWritten = new Set(mocked.setItemAsync.mock.calls.map((call) => call[0]));
    expect([...keysWritten]).toEqual([TOKEN_KEY]);
    await expect(readToken()).resolves.toBe('second');
  });

  it('treats an empty string as clearing, never as a stored credential', async () => {
    await saveToken('real');
    await saveToken('');

    expect(mocked.setItemAsync).toHaveBeenCalledTimes(1);
    await expect(readToken()).resolves.toBeNull();
  });
});
