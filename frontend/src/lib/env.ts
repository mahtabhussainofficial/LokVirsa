export interface PublicEnv {
  appName: string;
  apiBaseUrl: string;
}

function validateApiBaseUrl(rawUrl: string): string {
  let parsed: URL;
  try {
    parsed = new URL(rawUrl);
  } catch {
    throw new Error("NEXT_PUBLIC_API_BASE_URL must be a valid http or https URL.");
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new Error("NEXT_PUBLIC_API_BASE_URL must use http or https.");
  }

  const isLocalhost =
    parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1";
  if (process.env.NODE_ENV === "production" && !isLocalhost && parsed.protocol !== "https:") {
    throw new Error("NEXT_PUBLIC_API_BASE_URL must use https in production.");
  }

  return rawUrl;
}

export function getPublicEnv(): PublicEnv {
  const apiBaseUrl = validateApiBaseUrl(
    process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1",
  );

  return {
    appName: process.env.NEXT_PUBLIC_APP_NAME ?? "LokVirsa",
    apiBaseUrl,
  };
}
