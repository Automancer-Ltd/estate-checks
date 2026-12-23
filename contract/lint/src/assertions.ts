const a = x as string;
// SAFETY: it is checked above.
const b = x as string;
// SAFETY:
const c = x as string;
/* SAFETY: a block. */ const d = x as string;
// SAFETY: before an export.
export const e = x as string;
const g = x as const, h = <string>x, i = x as unknown as string, j = (x as unknown) as string, k = x as const as string;
// SAFETY: covers the whole call.
f(x as string, () => { return y as number; });
f(
  // SAFETY: right here.
  x as string,
  z as string,
);
// not SAFETY: words come before it
const l = x as string;
// UNSAFETY: not the marker
const m = x as string;
function n() {
  // SAFETY: on the return.
  return x as string;
}
class P {
  // SAFETY: on the field.
  q = x as string;
  r = x as string;
}
const w1: unknown = { a: 1 }; const w2 = w1 as { a: number };
const w3: Record<string, unknown> = { a: 1 }; const w4 = w3 as { a: number }, w5 = w3 as Record<string, number>, w6 = w3 as Other;
const w7: object = make(); const w8 = w7 as { a: number };
const w9 = { a: 1 } as unknown; const w10 = w9 as { a: number };
const w11 = known as object; const w12 = w11 as string[]; const w13 = w11 as Thing;
const known: Thing = get();
function inner(t: Thing) { const wide = t as unknown; return wide as Thing; }
let v1: unknown = 1; const v2 = v1 as number;
const v3: Readonly<Record<PropertyKey, any>> = [1]; const v4 = v3 as { [key: string]: number };
