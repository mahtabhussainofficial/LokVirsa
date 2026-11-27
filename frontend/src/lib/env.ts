export interface PublicEnv {
  appName: string;
  apiBaseUrl: string;
}

export function getPublicEnv(): PublicEnv {
  return {
    appName: process.env.NEXT_PUBLIC_APP_NAME ?? "LokVirsa",
    apiBaseUrl: process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1",
  };
}
