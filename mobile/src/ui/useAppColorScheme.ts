/** The device scheme, narrowed to the two values the theme understands. */

import { useColorScheme } from 'react-native';

export function useAppColorScheme(): 'light' | 'dark' {
  return useColorScheme() === 'dark' ? 'dark' : 'light';
}
