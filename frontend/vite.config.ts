import tailwindcss from '@tailwindcss/vite';
import adapter from '@sveltejs/adapter-auto';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig, loadEnv } from 'vite';

export default defineConfig(({ mode }) => ({
	plugins: [
		tailwindcss(),
		sveltekit({
			compilerOptions: {
				// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},
			adapter: adapter()
		})
	],
	server: {
		// FastAPI backend (uvicorn app.main:app) — same-origin in dev, no CORS needed.
		// API_URL comes from frontend/.env (template in .env.example) or the real environment.
		proxy: { '/api': loadEnv(mode, process.cwd(), '').API_URL || 'http://127.0.0.1:8000' }
	}
}));
