/**
 * The base component props Kavya and Manoj build against. M-B2 implements the components
 * themselves; these are the signatures, and they are what must not drift.
 */

import type { ReactElement, ReactNode } from 'react';
import type { StyleProp, ViewStyle } from 'react-native';

import type { TourId } from '@/lib/tour/anchors';

export interface BaseProps {
  /** Required on anything Sneha must drive from a test. */
  readonly testID?: string;
  readonly accessibilityLabel?: string;
  readonly style?: StyleProp<ViewStyle>;
  /**
   * Makes this control a possible step of the first-login guided tour. Passing it only
   * registers an anchor; the component looks and behaves exactly the same without one, and
   * nothing here knows whether a tour is running. See `@/lib/tour/anchors`.
   */
  readonly tourId?: TourId;
}

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';

export interface ButtonProps extends BaseProps {
  readonly label: string;
  readonly onPress: () => void;
  readonly variant?: ButtonVariant;
  readonly loading?: boolean;
  readonly disabled?: boolean;
  /** Both sizes honour the 44 px floor; a screen cannot shrink a control below it. */
  readonly size?: 'md' | 'lg';
}

export interface FieldProps extends BaseProps {
  readonly label: string;
  readonly value: string;
  readonly onChangeText: (next: string) => void;
  readonly error?: string;
  readonly keyboard?: 'default' | 'email' | 'phone' | 'number';
  readonly secure?: boolean;
  readonly autoComplete?: 'email' | 'password' | 'one-time-code' | 'off';
}

export interface ScreenProps extends BaseProps {
  readonly title?: string;
  readonly onRefresh?: () => void;
  readonly refreshing?: boolean;
  readonly children: ReactNode;
}

export interface CardProps extends BaseProps {
  readonly children: ReactNode;
  readonly onPress?: () => void;
}

export interface EmptyStateProps extends BaseProps {
  readonly title: string;
  readonly body?: string;
  readonly action?: { readonly label: string; readonly onPress: () => void };
}

export interface ErrorStateProps extends BaseProps {
  readonly title: string;
  readonly body: string;
  readonly onRetry?: () => void;
}

export interface SkeletonProps extends BaseProps {
  readonly lines?: number;
}

export type RenderData<T> = (data: T) => ReactElement;
