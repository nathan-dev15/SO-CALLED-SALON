/**
 * Tour anchors: the convention that lets a first-login guided tour point at a control
 * without the control knowing a tour exists.
 *
 * This file is the *convention and the registry only*. The overlay itself, and every step
 * of tour content, is M-B5 (mine, M2), M-D8 (Kavya, M4) and M-E9 (Manoj, M5). It is defined
 * now because retrofitting it later would mean editing every screen Kavya and Manoj have
 * written by then.
 *
 * How a developer uses it: pass `tourId` to a base component, or call `useTourAnchor` on a
 * custom view. Nothing else. A screen never imports the overlay, never checks whether a
 * tour is running, and behaves identically when there is none.
 */

import { useCallback, useEffect, useRef } from 'react';
import type { ComponentRef } from 'react';
import type { View } from 'react-native';

/**
 * Whatever a `<View>` ref resolves to in this React Native version — `ReactNativeElement`
 * under the new architecture. Named this way so a React Native upgrade cannot break it.
 */
export type AnchorView = ComponentRef<typeof View>;

/**
 * The domain prefix mirrors the query-key namespace rule, so ownership is visible in the
 * id: Kavya registers `customer.*`, Manoj `partner.*` and `stylist.*`, and the shell owns
 * `shell.*`. The suffix convention is `screen.control`, e.g. `customer.discovery.search`.
 */
export type TourDomain = 'shell' | 'customer' | 'partner' | 'stylist';

export type TourId = `${TourDomain}.${string}`;

/** What the overlay needs in order to highlight a control: where it is on screen. */
export interface TourAnchorRect {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
}

export interface TourAnchor {
  readonly id: TourId;
  /**
   * Measured on demand, not cached, so rotation and scrolling cannot hand the overlay a
   * stale rectangle. Resolves null when the view has gone away mid-measure.
   */
  measure(): Promise<TourAnchorRect | null>;
}

type Listener = (ids: readonly TourId[]) => void;

const anchors = new Map<TourId, TourAnchor>();
const listeners = new Set<Listener>();

function notify(): void {
  const ids = [...anchors.keys()];
  for (const listener of listeners) {
    listener(ids);
  }
}

/** Registers an anchor and returns the function that removes it. */
export function registerTourAnchor(anchor: TourAnchor): () => void {
  anchors.set(anchor.id, anchor);
  notify();
  return () => {
    // Only remove our own registration: a remount may have replaced it already.
    if (anchors.get(anchor.id) === anchor) {
      anchors.delete(anchor.id);
      notify();
    }
  };
}

/**
 * Resolves an id to a live anchor, or null when that control is not on screen. A tour step
 * whose anchor is missing is skipped, never blocked on — the tour must never trap the user.
 */
export function resolveTourAnchor(id: TourId): TourAnchor | null {
  return anchors.get(id) ?? null;
}

export function registeredTourAnchors(): readonly TourId[] {
  return [...anchors.keys()];
}

export function subscribeTourAnchors(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Test helper. Never called by application code. */
export function resetTourAnchors(): void {
  anchors.clear();
  notify();
}

/**
 * Attaches a view to the registry. Base components call this for you when given `tourId`;
 * use it directly only for a custom view that is not one of them.
 */
export function useTourAnchor(id: TourId | undefined): (view: AnchorView | null) => void {
  const viewRef = useRef<AnchorView | null>(null);

  useEffect(() => {
    if (id === undefined) {
      return;
    }
    return registerTourAnchor({
      id,
      measure: () =>
        new Promise((resolve) => {
          const view = viewRef.current;
          if (view === null) {
            resolve(null);
            return;
          }
          view.measureInWindow((x, y, width, height) => {
            // A collapsed rectangle means the view is laid out but not visible.
            resolve(width === 0 && height === 0 ? null : { x, y, width, height });
          });
        }),
    });
  }, [id]);

  return useCallback((view: AnchorView | null) => {
    viewRef.current = view;
  }, []);
}
