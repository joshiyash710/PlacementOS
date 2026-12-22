// Ambient types for jest-axe v9. The published @types/jest-axe only tracks the
// old v3 API, and jest-axe@9 ships no types of its own, so we declare the
// minimal surface this project uses (axe + the toHaveNoViolations matcher).
declare module "jest-axe" {
  export interface AxeResults {
    violations: unknown[];
  }
  /** Runs axe-core against a DOM node or HTML string. */
  export function axe(
    html: Element | string,
    options?: Record<string, unknown>,
  ): Promise<AxeResults>;
  /** Jest matcher map (passed to expect.extend) asserting no a11y violations. */
  export const toHaveNoViolations: {
    toHaveNoViolations(...args: unknown[]): { pass: boolean; message(): string };
  };
  export function configureAxe(
    options?: Record<string, unknown>,
  ): typeof axe;
}

declare namespace jest {
  interface Matchers<R> {
    toHaveNoViolations(): R;
  }
}
