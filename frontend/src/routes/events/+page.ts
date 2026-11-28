import { events } from '#lib/api.js';
import type { PageLoad } from './$types';

// Doesn't read `url`, so switching ?view / ?d doesn't refetch.
export const load: PageLoad = async ({ fetch }) => ({ events: await events.list(fetch) });
