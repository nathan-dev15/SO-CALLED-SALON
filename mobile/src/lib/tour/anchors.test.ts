/**
 * The anchor registry. The overlay is M-B5; this proves the convention it will rely on.
 */

import {
  registerTourAnchor,
  registeredTourAnchors,
  resetTourAnchors,
  resolveTourAnchor,
  subscribeTourAnchors,
} from './anchors';
import type { TourAnchor, TourId } from './anchors';

function anchor(id: TourId): TourAnchor {
  return { id, measure: async () => ({ x: 0, y: 0, width: 10, height: 10 }) };
}

describe('the tour anchor registry', () => {
  beforeEach(resetTourAnchors);

  it('resolves a registered anchor and forgets it when unregistered', () => {
    const remove = registerTourAnchor(anchor('customer.discovery.search'));
    expect(resolveTourAnchor('customer.discovery.search')).not.toBeNull();

    remove();
    expect(resolveTourAnchor('customer.discovery.search')).toBeNull();
  });

  it('returns null for a control that is not on screen, so a step is skipped not blocked', () => {
    expect(resolveTourAnchor('partner.calendar.today')).toBeNull();
  });

  it('does not let a stale unregister remove a remounted anchor', () => {
    const removeFirst = registerTourAnchor(anchor('shell.tabs.home'));
    registerTourAnchor(anchor('shell.tabs.home'));

    removeFirst();

    expect(resolveTourAnchor('shell.tabs.home')).not.toBeNull();
  });

  it('tells a subscriber what is currently anchored', () => {
    const seen: (readonly TourId[])[] = [];
    const unsubscribe = subscribeTourAnchors((ids) => seen.push(ids));

    registerTourAnchor(anchor('stylist.availability.add'));

    expect(seen.at(-1)).toEqual(['stylist.availability.add']);
    unsubscribe();
  });

  it('keeps ownership visible in the id prefix', () => {
    registerTourAnchor(anchor('customer.discovery.search'));
    registerTourAnchor(anchor('partner.dashboard.today'));

    const ids = registeredTourAnchors();

    expect(ids.filter((id) => id.startsWith('customer.'))).toHaveLength(1);
    expect(ids.filter((id) => id.startsWith('partner.'))).toHaveLength(1);
  });
});
