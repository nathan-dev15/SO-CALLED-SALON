/**
 * The one button. It exists in M-B1 to prove the base-component contract end to end:
 * typed props, a 44 px floor a screen cannot defeat, an accessible name, and the `tourId`
 * anchor convention. M-B2 adds the remaining components and the full visual treatment.
 */

import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { useTourAnchor } from '@/lib/tour/anchors';
import { MIN_TAP_TARGET, themeFor } from '@/ui/theme';
import type { ButtonProps } from '@/ui/types';

import { useAppColorScheme } from './useAppColorScheme';

export function Button({
  label,
  onPress,
  variant = 'primary',
  loading = false,
  disabled = false,
  size = 'md',
  testID,
  accessibilityLabel,
  style,
  tourId,
}: ButtonProps) {
  const theme = themeFor(useAppColorScheme());
  const anchorRef = useTourAnchor(tourId);
  const inert = disabled || loading;

  const background =
    variant === 'primary'
      ? theme.colors.accent
      : variant === 'danger'
        ? theme.colors.danger
        : variant === 'secondary'
          ? theme.colors.surface
          : 'transparent';

  const foreground =
    variant === 'primary'
      ? theme.colors.onAccent
      : variant === 'danger'
        ? theme.colors.onDanger
        : theme.colors.text;

  return (
    <View ref={anchorRef} style={style}>
      <Pressable
        testID={testID}
        accessibilityRole="button"
        accessibilityLabel={accessibilityLabel ?? label}
        accessibilityState={{ disabled: inert, busy: loading }}
        disabled={inert}
        onPress={onPress}
        style={[
          styles.base,
          {
            backgroundColor: background,
            borderColor: variant === 'secondary' ? theme.colors.border : 'transparent',
            minHeight: size === 'lg' ? 52 : MIN_TAP_TARGET,
            borderRadius: theme.radius.md,
            paddingHorizontal: theme.spacing.md,
            opacity: inert ? 0.5 : 1,
          },
        ]}
      >
        {loading ? (
          <ActivityIndicator color={foreground} />
        ) : (
          <Text style={[styles.label, { color: foreground }]}>{label}</Text>
        )}
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  base: {
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: StyleSheet.hairlineWidth,
    // The floor is here, not in the caller's style, so a screen cannot shrink it.
    minWidth: MIN_TAP_TARGET,
  },
  label: {
    fontSize: 16,
    fontWeight: '600',
  },
});
