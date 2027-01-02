import {SAMPLE_OFFERS} from './sample-data';
import type {OffersData} from './types';

export async function readOffers(_token: string): Promise<OffersData> {
  return SAMPLE_OFFERS;
}
