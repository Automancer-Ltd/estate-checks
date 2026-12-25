import { Schema, SchemaParser, pipe } from "effect";
import { decodeSync as decodeNow, Struct } from "effect/Schema";
const Body = Schema.Struct({ a: Schema.String });
const top = Schema.decodeUnknownSync(Schema.Struct({ a: Schema.String }));
export function a(input: string) {
  Schema.decodeUnknownSync(Schema.Struct({ a: Schema.String }))(input);
  Schema.decodeUnknownSync(Body)(input);
  Schema.decodeUnknownSync(Schema.fromJsonString(Body))(input);
  Schema.is(Schema.Literal(input));
  Schema.asserts(Schema.Struct({}), input);
  decodeNow(Struct({ b: Schema.Number }));
  const local = Schema.Struct({ c: Schema.Number });
  Schema.encodeSync(local);
  Schema.encodeSync(local.pipe(Schema.brand("X")));
  const dependent = Schema.Struct({ [input]: Schema.Number });
  Schema.encodeSync(dependent);
  let changing = Schema.Struct({ c: Schema.Number });
  changing = Body;
  Schema.encodeSync(changing);
  Schema.encodeSync(Schema.toType(Body));
  Schema.encodeSync(Schema.toType(Schema.Struct({ d: Schema.Number })));
  SchemaParser.makeEffect(Body.annotate({ title: "x" }));
  Schema.Struct({ e: Schema.Number }).make({ e: 1 });
  Body.make({ a: "x" });
  Schema.decodeSync(pipe(Body, Schema.brand("Y")));
  Schema.decodeSync(Schema.Struct({ f: Schema.suspend(() => Body) }));
  Schema.decodeSync(Schema.Struct({ g: this.schema }));
  Schema.decodeSync(...many);
  Schema.decodeWeird(Schema.Struct({}));
}
const arrow = () => Schema.decodeUnknownOption(Schema.Union([Schema.String, Schema.Number]));
class K { field = Schema.is(Schema.Struct({ a: Schema.String })); go(x: string) { return Schema.is(Schema.Struct({ a: Schema.String }))(x); } }
