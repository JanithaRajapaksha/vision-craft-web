/**
 * Centralized Application Configuration for Vision Craft Web.
 *
 * Avoid duplicating `process.env.NODE_ENV` or `NEXT_PUBLIC_*` checks across
 * components. Import `appConfig` or `isDemoModeEnabled()` from this module.
 *
 * Environment resolution:
 *  - `NEXT_PUBLIC_APP_ENV` ("development" | "staging" | "production") takes precedence
 *  - falls back to `process.env.NODE_ENV`
 *
 * `DEMO_MODE` resolution:
 *  - In `production`: ALWAYS `false` (cannot be accidentally enabled).
 *  - In `development`: defaults to `true` unless `NEXT_PUBLIC_DEMO_MODE=false`.
 *  - In `staging`: defaults to `false` unless `NEXT_PUBLIC_DEMO_MODE=true`.
 */

export type AppEnvironment = "development" | "staging" | "production";

export interface AppFeatureFlags {
  demoLogin: boolean;
  sample3dModel: boolean;
  samplePcbBoard: boolean;
  devShortcuts: boolean;
}

export interface AppConfig {
  environment: AppEnvironment;
  demoMode: boolean;
  isDevelopment: boolean;
  isStaging: boolean;
  isProduction: boolean;
  apiUrl: string;
  appName: string;
  companyName: string;
  defaultCurrency: string;
  currencySymbol: string;
  whatsappNumber: string;
  features: AppFeatureFlags;
}

const rawEnv = process.env.NEXT_PUBLIC_APP_ENV || process.env.NODE_ENV;
const rawDemoMode = process.env.NEXT_PUBLIC_DEMO_MODE;

const isProduction: boolean =
  rawEnv === "production" || rawEnv === "prod";
const isStaging: boolean =
  rawEnv === "staging" || rawEnv === "stage";
const isDevelopment: boolean = !isProduction && !isStaging;

const environment: AppEnvironment = isProduction
  ? "production"
  : isStaging
  ? "staging"
  : "development";

// Static boolean expression so Next.js/SWC can constant-fold and tree-shake
// dev/demo-only components (and credentials) out of production bundles.
export const IS_DEMO_MODE: boolean = isProduction
  ? false
  : rawDemoMode === "true" || rawDemoMode === "1"
  ? true
  : rawDemoMode === "false" || rawDemoMode === "0"
  ? false
  : isDevelopment;

const demoMode: boolean = IS_DEMO_MODE;

export const appConfig: AppConfig = {
  environment,
  demoMode,
  isDevelopment,
  isStaging,
  isProduction,
  apiUrl: process.env.NEXT_PUBLIC_API_URL || "/api/v1",
  appName: process.env.NEXT_PUBLIC_APP_NAME || "Vision Craft OS",
  companyName: process.env.NEXT_PUBLIC_COMPANY_NAME || "Vision Craft",
  defaultCurrency: process.env.NEXT_PUBLIC_DEFAULT_CURRENCY || "LKR",
  currencySymbol: process.env.NEXT_PUBLIC_CURRENCY_SYMBOL || "Rs. ",
  whatsappNumber: process.env.NEXT_PUBLIC_WHATSAPP_NUMBER || "94754339117",
  features: {
    demoLogin: demoMode,
    sample3dModel: demoMode,
    samplePcbBoard: demoMode,
    devShortcuts: demoMode,
  },
};

/**
 * Single helper for checking whether Demo Mode is enabled.
 */
export function isDemoModeEnabled(): boolean {
  return demoMode;
}
