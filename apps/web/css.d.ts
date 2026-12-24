/**
 * TypeScript 6 enables noUncheckedSideEffectImports by default.
 * Next.js processes CSS imports at build time, but TypeScript needs an
 * ambient declaration to recognize side-effect stylesheet imports.
 */
declare module "*.css" {}
