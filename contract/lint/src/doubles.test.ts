import { vi, expect, it, test, describe, beforeEach } from "vitest";
import * as V from "vitest";
import { it as effectIt, layer, flakyTest } from "@effect/vitest";
import { Effect, Layer, ManagedRuntime } from "effect";
import { setTimeout as delay } from "node:timers/promises";
import type { vi as viType } from "vitest";
import { makeService } from "./service";
vi.fn(); vi.fn(() => 1); vi.fn(undefined); vi.fn(impl); V.vi.fn(impl); vi.stubGlobal("fetch", x); vi.mock("./a"); vi.doMock("./a"); vi["mock"]("./a"); jest.mock("./a"); vi.spyOn(a, "b").mockReturnValue(1); spy.mockImplementationOnce(f); viType.fn(impl);
Layer.mock(Tag, {}); vi.importMock("./a");
globalThis.fetch = f; window.navigator.clipboard = c; fetch = f; Element.prototype.scrollIntoView = f; document.querySelector = f; Date.now = f; Math.random = f; performance.mark = f; navigator.clipboard.read = f; window["fetch"] = f; myObject.fetch = f;
delete window.fetch; delete globalThis.x; delete navigator.gpu;
Object.defineProperty(window, "fetch", {}); Object.defineProperty(navigator, "clipboard", {}); Object.defineProperties(window, { fetch: {}, "Worker": {}, other: {} }); Object.assign(globalThis, { Date: 1, x: 2 }); Reflect.set(window, "fetch", 1); Reflect.deleteProperty(window, "fetch"); Object.defineProperty(HTMLElement.prototype, "offsetWidth", {}); Object.defineProperty(window, name, {});
function local(window: any) { window.fetch = 1; const document = {}; document.querySelector = 1; }
Effect.runPromise(e); Effect.runSync(e); ManagedRuntime.make(l); Effect.runFork; Effect.succeed(1); NotEffect.runPromise(e);

it("sleeps", async () => {
  await new Promise((r) => setTimeout(r, 100));
  await new Promise((r) => { setTimeout(() => r(), 100); });
  await new Promise((r) => setTimeout(() => { r(1); }, 100));
  await new Promise((r) => { log(); setTimeout(r, 100); });
  await delay(5); await scheduler.wait(5); await Bun.sleep(5); await other(5);
  await act(async () => { await new Promise((r) => window.setTimeout(r, 1)); });
  await helper(async () => { await new Promise((r) => setTimeout(r, 1)); });
});
it("fakes", async () => { vi.useFakeTimers(); await new Promise((r) => setTimeout(r, 1)); vi.useRealTimers(); await new Promise((r) => setTimeout(r, 1)); });
beforeEach(async () => { await delay(1); });
async function helper2() { await delay(1); }
effectIt.live("lives", () => Effect.gen(function* () { yield* Effect.sleep(1); }));
effectIt.effect("does not", () => Effect.gen(function* () { yield* Effect.sleep(1); }));
layer(L)("group", (it) => { it.live("x", () => Effect.sleep(1)); it.effect("y", () => Effect.void, 5000); });

test("a", f, 5000); test("a", f, { timeout: 5000 }); test("a", { timeout: 5000, retry: 2 }, f); test("a", { retry: 0 }, f); test("a", f, limit); test("a", f, () => 1); describe("a", { retry: 3 }, f); beforeEach(f, 5000);
const options = { timeout: 1, retry: 1 }; test("b", options, f); test("b", f, options); test.each([1])("c", f, 100); test.skipIf(x)("d", f, 100); test.each([1]); test.skipIf(x);
effectIt.effect.prop("p", [a], f, { timeout: 3 }); flakyTest(e); vi.setConfig({ testTimeout: 5, retry: 1, hookTimeout: 1, other: 1 });

expect.poll(() => spy).toHaveBeenCalled(); expect.poll(() => spy).not.toHaveBeenCalledTimes(1); expect.poll(() => requests.length).toBe(1); expect.poll(() => requests).toHaveLength(1); expect.poll(() => spy.mock.calls).toBe(1); expect.poll(() => ref.current).toHaveBeenCalled(); expect.poll(() => value).toBe(1);
vi.waitFor(() => expect(spy).toHaveBeenCalled()); vi.waitFor(() => { expect(requests).toHaveLength(2); }); vi.waitFor(() => { log(); expect(spy).toHaveBeenCalled(); }); vi.waitFor(() => { return requests.length; }); vi.waitFor(() => expect(x).not.toHaveReturned());
