// eslint-disable-next-line anti-slop/no-runtime-typeof
typeof a;
// oxlint-disable-next-line anti-slop/no-runtime-typeof -- it is a probe
typeof a;
// oxlint-disable-next-line no-runtime-typeof -- short name
typeof a;
// oxlint-disable-next-line other/rule -- another rule
typeof a;
typeof a; // eslint-disable-line -- everything
typeof a; // oxlint-disable-line anti-slop/no-runtime-typeof, other/rule -- two
/* eslint-disable anti-slop/no-runtime-typeof -- a stretch */
typeof a; const s = x as string;
/* eslint-enable anti-slop/no-runtime-typeof */
typeof a;
/* oxlint-disable -- everything */
typeof a; const t = x as string;
/* oxlint-enable */
typeof a;
// @effect-diagnostics-next-line floatingEffect:off
// @effect-diagnostics floatingEffect:off -- known
// @effect-diagnosticsx
/* eslint-disable-next-line anti-slop/no-runtime-typeof */
typeof a;
/*
 * oxlint-disable-next-line anti-slop/no-runtime-typeof
 */
typeof a;
// oxlint-disabled is a word
/** eslint-disable no-console -- doc comment */
