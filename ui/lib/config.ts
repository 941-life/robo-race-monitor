// Optional default address only. Credentials must never be baked into a public build.
export const config = { apiUrl: process.env.NEXT_PUBLIC_API_URL ?? "" };
