import { defineConfig } from 'vite';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('./account-alpha', import.meta.url));
const output = fileURLToPath(new URL('./account-alpha-dist', import.meta.url));

export default defineConfig(({ command, mode }) => {
  if (command !== 'build' || mode !== 'account-alpha') {
    throw new Error('The teaching alpha requires its dedicated build invocation.');
  }
  return {
    root,
    base: '/',
    publicDir: false,
    envDir: false,
    envPrefix: 'SEBAVERSE_ACCOUNT_PUBLIC_',
    plugins: [{
      name: 'sebaverse-account-alpha-build-only',
      configResolved(config) {
        if (
          config.command !== 'build' || config.mode !== 'account-alpha'
          || config.root !== root || config.base !== '/' || config.publicDir !== ''
          || resolve(config.root, config.build.outDir) !== output
          || config.build.watch || config.build.sourcemap || config.build.assetsInlineLimit !== 0
        ) {
          throw new Error('The teaching alpha requires its dedicated output and build settings.');
        }
      },
    }],
    build: {
      outDir: output,
      emptyOutDir: true,
      assetsInlineLimit: 0,
      sourcemap: false,
    },
  };
});
