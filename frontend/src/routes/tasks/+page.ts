import { tasks } from '#lib/api.js';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ fetch }) => ({ tasks: await tasks.list(fetch) });
