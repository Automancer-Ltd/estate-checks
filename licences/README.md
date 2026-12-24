# Whose work is in this program

Our 44 lint rules, in `src/lint`, were rewritten in Blood from the plugins below: what they look for, and most of what they say. Each is under the
MIT License, whose text follows. The Rat Stack was read at commit `c7aca40`, and anti-slop at `c44ef22`.

- The [Rat Stack](https://github.com/joelhooks/rat-stack): `effect-tests`, `no-comments` and `rat-stack-patterns`. Copyright (c) 2026 Joel Hooks
- [anti-slop](https://github.com/dmmulroy/anti-slop): `anti-slop` and `anti-slop-effect`. Copyright (c) 2026 Dillon Mulroy
- landmines, as the Rat Stack carries it: `landmines`. Copyright (c) 2026 Interfere, Inc.
- ESLint Stylistic, inside anti-slop. Copyright OpenJS Foundation and other contributors, <www.openjsf.org>

Blood's own library is built into the program. Its licence is in [blood/LICENSE](blood/LICENSE), and what it takes from others in
[blood/THIRD-PARTY-NOTICES.md](blood/THIRD-PARTY-NOTICES.md).

oxlint and fallow are not part of this program. It fetches them from where they are published.

## MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
