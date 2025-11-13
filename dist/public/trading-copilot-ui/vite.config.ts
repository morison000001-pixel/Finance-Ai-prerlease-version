import path from 'path';
import { defineConfig, loadEnv, type ConfigEnv, type PluginOption } from 'vite';
import react from '@vitejs/plugin-react';
import { visualizer } from 'rollup-plugin-visualizer';
import { configDefaults } from 'vitest/config';

export default defineConfig((config: ConfigEnv) => {
  const { mode } = config;
    const env = loadEnv(mode, '.', '');
    const analyzeBundle = String(process.env.ANALYZE ?? '').toLowerCase() === 'true';

    const plugins: PluginOption[] = [react()];

    if (analyzeBundle) {
      plugins.push(
        visualizer({
          filename: 'dist/bundle-report.html',
          template: 'treemap',
          gzipSize: true,
          brotliSize: true,
        }),
        visualizer({
          filename: 'dist/bundle-report.json',
          template: 'raw-data',
        }),
      );
    }

    return {
      server: {
        port: 3000,
        host: '0.0.0.0',
      },
      plugins,
      define: {
        'process.env.API_KEY': JSON.stringify(env.LLM_API_KEY),
        'process.env.LLM_API_KEY': JSON.stringify(env.LLM_API_KEY)
      },
      resolve: {
        alias: {
          '@': path.resolve(__dirname, '.'),
        }
      },
      build: {
        sourcemap: analyzeBundle,
      },
      test: {
        environment: 'jsdom',
        setupFiles: './setupTests.ts',
        globals: true,
        css: true,
        exclude: [...configDefaults.exclude, 'tests/e2e/**', '**/tests/e2e/**'],
      }
    };
});
