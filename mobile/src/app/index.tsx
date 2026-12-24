/**
 * The one screen in M-B1. It exists to prove the shell runs: the theme applies, a base
 * component renders with its tour anchor, and the app starts. It is not a product screen
 * and it will be replaced by the role-gated groups in M-C2a.
 *
 * It makes no API call: nothing here needs a session yet.
 */

import { StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Button } from '@/ui/Button';
import { themeFor } from '@/ui/theme';
import { useAppColorScheme } from '@/ui/useAppColorScheme';

export default function FoundationScreen() {
  const theme = themeFor(useAppColorScheme());

  return (
    <SafeAreaView style={[styles.fill, { backgroundColor: theme.colors.background }]}>
      <View style={styles.content}>
        <Text style={[styles.title, { color: theme.colors.text }]}>SO-CALLED SALON</Text>
        <Text style={[styles.body, { color: theme.colors.textMuted }]}>
          Mobile foundation (M-B1). The shared layer is in place; screens arrive from M2.
        </Text>
        <Button
          label="Shell is running"
          onPress={() => undefined}
          testID="foundation-button"
          tourId="shell.foundation.confirm"
        />
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  content: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24, gap: 12 },
  title: { fontSize: 24, fontWeight: '700' },
  body: { fontSize: 16, textAlign: 'center' },
});
