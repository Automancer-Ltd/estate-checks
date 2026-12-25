let state = 0;
var older = 1;
{ let inner = 2; var hoisted = 3; }
function f() { let fine = 1; var alsoFine = 2; }
declare let ambient: number;
export let exported = 1;
namespace N { let within = 1; }
for (let i = 0; i < 1; i++) {}
const hex1 = bytes.map((b) => b.toString(16).padStart(2, "0")).join("");
const hex2 = bytes.map(function (b) { return b.toString(16).padStart(2, "0"); });
const hex3 = one.toString(16).padStart(2, "0"), hex4 = bytes.map((b) => b.toString(16).padStart(4, "0")), hex5 = bytes.forEach((b) => b.toString(16).padStart(2, "0"));
const list = [1, 2, 3];
const made: number[] = get();
let moving = [1];
moving = [2];
const u1 = list.filter(Boolean).map(g), u2 = list.map(g).filter(Boolean), u3 = made.filter(Boolean).map(g), u4 = unknownThing.filter(Boolean).map(g), u5 = moving.filter(Boolean).map(g);
const u6 = list.map(g).map(g), u7 = list.slice(1).filter(h).map(g), u8 = list["filter"](h).map(g), u9 = (list as number[]).filter(h)!.map(g), u10 = list.filter(h)?.map(g);
function rest(...more: string[]) { return more.filter(Boolean).map(g); }
function param(given: readonly string[], loose: Array<string>, tuple: [string, string]) { given.filter(h).map(g); loose.filter(h).map(g); tuple.filter(h).map(g); }
const r1 = list.reduce((all, x) => Object.assign({}, all, { x }), {}), r2 = list.reduce((all, x) => all.concat(x), []), r3 = list.reduce((all, x) => all.concat(x), start);
const r4 = list.reduce((all, x) => { const copy = all; return Array.from(copy); }, []), r5 = list.reduce((all = [], x) => all.slice(), []), r6 = list.reduceRight((all, x) => Object.assign(all, { x }), {});
const s1 = { ...(on ? { a } : {}) }, s2 = { ...(on ? {} : { a }) }, s3 = { ...(on && { a }) }, s4 = [...(on ? [] : [a])], s5 = { ...((on ? {} : b)) };
const d1 = a ? 1 : b ? 2 : 3, d2 = a ? 1 : b ? 2 : c ? 3 : 4, d3 = (a ? (b ? (c ? 1 : 2) : 3) : 4) as number, d4 = a ? f(b ? 1 : c ? 2 : 3) : 4;
const m1 = k === "a" ? 1 : k === "b" ? 2 : 3, m2 = "a" === k ? 1 : k === 2 ? 2 : 3, m3 = k === "a" ? 1 : j === "b" ? 2 : 3, m4 = k === "a" ? 1 : (k === `b` ? 2 : 3), m5 = k > 1 ? 1 : k > 2 ? 2 : 3;
if (typeof x === "string" || typeof x === "undefined" || "undefined" != typeof x || typeof x !== 'object') {}
const isText = (v: unknown): v is string => typeof v === "string";
Reflect.get(a, "b"); Reflect.apply(f, a, []); Reflect["get"](a, "b"); Reflect.set(a, "b", 1);
function shadow(Reflect: any) { Reflect.get(a); }
const shape = 1, userShape = { shape, xShape: 1 }, y = userShape.shape;
import { shapeOf, type Shape as S } from "./shapes";
export { shape, y as shapeTwo };
export { shapeThree } from "./other";
type Shaped<ShapeT> = { [ShapeK in ShapeT]: string };
class Shaper { #shape = 1; shapeless() { return this.#shape; } }
