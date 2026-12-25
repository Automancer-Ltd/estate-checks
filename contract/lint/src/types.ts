type Any1 = unknown; type Any2 = Any1 | string; type Any3<T = unknown> = T; type Any4 = Any3; type Any5 = Any3<string>; type Loop = Loop | string; type Obj = object;
function f1(a: unknown, cause: unknown, b: unknown | string, c: Any1, d?: unknown, ...e: unknown[]): unknown { return a; }
function f2(a: object, b: Obj, c: Obj | null, { d }: object): Promise<unknown> { return a as never; }
function f3(v: unknown): v is string { return true; }
function f4(v: unknown): asserts v is string {}
function f5(v: unknown): asserts v {}
p.catch((e: unknown) => e).then(ok, (e: unknown) => e).then((e: unknown) => e);
p.catch(function (e: unknown) { return e; }, (e: unknown) => e);
const f6 = (a: string): Any1 => a, f7 = (): PromiseLike<Any2> => x, f8 = (): Array<unknown> => x, f9 = (): (unknown | null) => x;
type Fn = (a: unknown) => unknown; type Ctor = new (a: object) => unknown;
interface I { call(a: unknown): unknown; (a: object): void; new (a: unknown): I; [key: string]: unknown; other: unknown; }
class C { [key: string]: any; m(a: unknown): unknown { return a; } constructor(private a: unknown) {} set s(v: unknown) {} }
type D1 = Record<string, unknown>; type D2 = { [key: string]: any }; type D3 = { [K in "a"]: object }; type D4 = Record<string, {}>; type D5 = Record<string, { a?: never }>; type D6 = Record<string, string | unknown>;
type D7 = Record<string, unknown & string>; type D8 = Record<string, any & string>; type D9 = Partial<Record<string, unknown>>; type D10 = Pick<D1, "a">; type D11 = Omit<Record<string, any>, "a">; type D12 = Record<string, D1>;
interface Empty {} interface Full { a: string } interface Twice {} interface Twice { a: string }
type D13 = Record<string, Empty>; type D14 = Record<string, Full>; type D15 = Record<string, Twice>; type D16 = Array<Record<string, unknown>>; type D17<T> = Record<string, T>; type D18 = D17<unknown>; type D19 = D17<string>;
const u1: D1 = {}, u2: Array<D1> = [], u3: Map<string, Record<string, unknown>> = m;
function g<T extends Record<string, unknown>>(a: T, b: Record<string, unknown>) {}
function shadowed() { type Record<A, B> = string; let x: Record<string, unknown>; }
const k1: Record<string, string> = { a: "b" }, k2: Record<string, string> = {}, k3: unknown = [1], k4: object = () => 1, k5: { a: string } = { a: "b" }, k6: Record<"a", string> = { a: "b" }, k7: Full = { a: "b" };
const src = { a: "b" }; const k8: Record<string, string> = src, k9: unknown = src.a, k10: Record<string, string> = other;
type Bag = Record<string, string>; type Box<T> = { [key: string]: T }; type Both = { [K in string]: 1 }; type Keys = string | "a"; type Named = { a: string };
const k11: Bag = { a: "b" }, k12: Box<string> = { a: "b" }, k13: Box<string> = {}, k14: Both = { a: 1 }, k15: Record<Keys, string> = { a: "b" }, k16: Named = { a: "b" };
class W { p: Record<string, string> = { a: "b" }; "q": unknown = 1; accessor r: unknown = 1; ret(): Record<string, string> { return { a: "b" }; } }
const arrow = (): Record<string, string> => ({ a: "b" }), arrow2 = (): unknown => { return [1]; };
let late: unknown; late = { a: 1 }; late += 1;
const as1 = { a: 1 } as unknown, as2 = { a: 1 } as Record<string, number>, as3 = [1] as unknown as string, as4 = <unknown>{ a: 1 };
const isFull = (v: unknown): v is Full => true; function isThing(a: string, v: unknown): v is Full { return true; }
const full: Full = get(); const loose: unknown = get(); const inferred = { a: "b" };
isFull(full); isFull(loose); isFull({ a: "b" }); isFull(inferred); isThing("a", full); isFull(make()); isFull(typed()); isFull(full as Full); isFull(x as unknown); isFull(...many);
function typed(): Full { return x; }
type Cond<T> = T extends Record<string, unknown> ? T : never; type Inf<T> = T extends (infer U)[] ? Record<string, U> : never;
