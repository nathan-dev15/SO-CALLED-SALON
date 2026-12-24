import type {Salon} from '../marketplace/model';

/**
 * The salons to show on the home page: up to `limit`, taken in turn from each city so that no one city fills the strip.
 * Within a city the order of the list is kept. (The public list carries no approval date, so these are not "the newest".)
 */
export function pickSalons(salons: Salon[], limit = 6): Salon[] {
  const byCity = new Map<string, Salon[]>();
  for (const salon of salons) {
    const key = salon.city.trim().toLowerCase();
    byCity.set(key, [...(byCity.get(key) ?? []), salon]);
  }
  const queues = [...byCity.values()];
  const picked: Salon[] = [];
  for (let round = 0; picked.length < limit && queues.some((queue) => queue.length > round); round += 1) {
    for (const queue of queues) {
      if (queue[round] && picked.length < limit) picked.push(queue[round]);
    }
  }
  return picked;
}
