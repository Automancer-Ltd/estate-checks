import { defineConfig, defineProject, mergeConfig } from "vitest/config";
const shared = { testTimeout: 10 };
export default defineConfig({ test: { testTimeout: 5000, hookTimeout: 1, retry: 2, projects: [{ test: { name: "a", testTimeout: 1 } }, { test: shared }, "packages/*"] } });
export const b = defineConfig(() => ({ test: { retry: 0 } }));
export const c = defineConfig(() => { return { test: shared }; });
export const d = mergeConfig(base, defineProject({ test: { testTimeout: 1 } as const }));
