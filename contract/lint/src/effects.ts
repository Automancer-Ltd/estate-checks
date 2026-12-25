import { Context, Effect, Layer, Schema, Stream as S, Match, Predicate } from "effect";
import * as Ref from "effect/Ref";
import * as E2 from "effect/Effect";
import { tryPromise as attempt } from "effect/Effect";
import { make, makeUnsafe } from "effect/Deferred";
import { makeThing, makething, other } from "./things";
import { makeOther } from "../others";
import { makeOutside } from "outside";
import { retain } from "alchemy/RemovalPolicy";
import * as Policy from "alchemy";
import { DurableObject } from "cloudflare:workers";

class Files extends Context.Service<Files>()("Files", {
  make: Effect.gen(function* () {
    const named = Effect.fn("Files.named")(function* () { yield* Effect.void; });
    const bare = (id: string) => Effect.succeed(id);
    const spanned = (id: string) => Effect.succeed(id).pipe(Effect.withSpan("x"));
    const viaHelper = () => traced(Effect.void);
    function traced<A>(e: A) { return Effect.withSpan("y")(e as never); }
    const notEffect = () => 1;
    return {
      named, bare, spanned, viaHelper, notEffect,
      inline: Effect.gen(function* () { return 1; }),
      method() { return Effect.void.pipe(Effect.map(() => 1)); },
      "quoted": () => Effect.fail("no"),
      ["computed"]: () => Effect.fail("no"),
      ...others,
    };
  }),
}) {
  static make = Effect.gen(function* () { return Files.of({ run: () => Effect.sync(() => 1) }); }).pipe(Effect.orDie);
}
class Plain extends Base { static make = Effect.gen(function* () { return { a: Effect.void }; }); }
const anon = class extends Context.Service<X>()("Anon", { make: () => Effect.gen(function* () { const o = { go: () => Effect.sync(f) }; return o; }) }) {};

const a1 = Effect.mapError(run, () => new Failed({ reason: "x" }));
const a2 = run.pipe(Effect.mapError(() => new Failed({ reason: "x" })));
const a3 = run.pipe(Effect.tapError(Effect.logError), Effect.mapError(() => new Failed({ reason: "x" })));
const a4 = run.pipe(Effect.mapError((cause) => new Failed({ cause })));
const a5 = run.pipe(Effect.catch(() => Effect.fail(new Failed({}))));
const a6 = run.pipe(Effect.catchAll((_unused) => Effect.fail(Failed.make({}))));
const a7 = run.pipe(Effect.tapError((e) => log(e))).pipe(Effect.orElse(() => Effect.fail(new Failed({}))));
const a8 = run.pipe(Effect.catchCause(function () { return Effect.gen(function* () { yield* new Failed({}); }); }));
const a9 = run.pipe(Effect.mapError(() => Effect.make({})), Effect.mapError(() => lower.make({})), Effect.mapError(() => a.B.make()));
const a10 = run.pipe(Effect.mapError(() => ({ x: 1 })), Effect.mapError(() => new Failed({ ...rest })), Effect.mapError(() => new Failed({ "cause": 1 })));

const h1 = run.pipe(Effect.catch((e) => { if (e._tag === "A") return 1; switch (e._tag) { case "B": return 2; } return e.reason._tag === "C"; }));
const h2 = run.pipe(Effect.catchIf((e) => Predicate.isTagged(e, "A"), f), Effect.catchAll((e) => Predicate.isTagged("A")(e.reason)));
if (x._tag === "A" || "B" != x["_tag"] || x?._tag === "C" || x._tag === y) {}
switch (x._tag) { case "A": break; }
const t1 = { _tag: "A" }, t2 = { "_tag": "B", x: 1 }, t3 = { ["_tag"]: "C" }, t4 = { _tag: tag };
Match.value(v).pipe(Match.when({ _tag: "A" }, f), Match.not({ _tag: "B" }, f), Match.orElse({ _tag: "C" }));
interface Tagged { readonly _tag: "A"; "_tag": "B"; other: { _tag: "C" } }

const p1 = Effect.try(() => 1), p2 = Effect.tryPromise({ try: f }), p3 = Effect.tryPromise({ try: f, catch: g }), p4 = E2.try({ try: f, "catch": g }), p5 = attempt(f), p6 = Effect["try"](f), p7 = Effect.try();
class Gone extends Schema.TaggedError<Gone>()("Gone", { message: Schema.String }) {}
class Fixed extends Schema.TaggedError<Fixed>()("Fixed", { message: Schema.Literal("gone") }) {}
class Noted extends Schema.TaggedError<Noted>()("Noted", Schema.Struct({ message: Schema.String })) {}
class Two extends Schema.TaggedError<Two>()("Two", { message: Schema.String, id: Schema.String }) {}
class Annotated extends Schema.TaggedError<Annotated>()("A", { "message": Schema.Literal("x").annotate({}) }) {}

const q1 = Effect.acquireRelease(Effect.succeed(pool), close), q2 = Effect.acquireRelease(Effect.sync(() => pool), close);
const q3 = Effect.acquireRelease(Effect.sync(() => new Pool()), close), q4 = Effect.acquireRelease(Effect.sync(() => { const p = new Pool(); return p; }), close);
const q5 = Effect.acquireRelease(Effect.sync(() => { return this.pool; }), close), q6 = Effect.acquireRelease(Effect.sync((p = pool) => p), close);
const { acquireRelease, sync: later } = Effect;
const q7 = acquireRelease(later(() => pool.inner), close);
const loaded = await import("effect");
const q8 = loaded.Effect.acquireRelease(loaded.Effect.succeed(1), close);
const required = require("effect");
const q9 = required.Effect.acquireRelease(required.Effect.succeed(1), close);

const w1 = make(), w2 = Ref.make(0), w3 = Layer.effect(Tag, Ref.make(0)), w4 = Layer.succeed(Tag, makeUnsafe()), w5 = Layer.effect(Tag, Ref.makeUnsafe(0));
let w6 = Ref.make(0);
class Room extends DurableObject { latch = make(); static shared = make(); }
class NotRoom { latch = make(); go() { return make(); } }
const c1 = Effect.cached(run), c2 = () => Effect.cached(run), c3 = Layer.effect(Tag, Effect.gen(function* () { return yield* Effect.cachedWithTTL(run, 1); }));
const handler = { fetch: () => Effect.cached(run), other: Effect.fn("other")(function* () { yield* Effect.cached(run); }) };
function outer() { return () => Effect.cached(run); }
retain(); retain(true); Policy.retain(); Policy.RemovalPolicy.retain();

const loop = Effect.gen(function* () {
  while (true) { yield* Effect.sleep("1 second"); }
  for (const x of xs) { yield* Effect.sleep(1).pipe(Effect.asVoid); }
  for (;;) { Effect.sleep(1); }
  do { xs.map(() => Effect.sleep(1)); } while (yield* Effect.sleep(1));
});
