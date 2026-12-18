import { createBrowserClient } from "@supabase/ssr";
import type { SupabaseClient } from "@supabase/supabase-js";

const supabaseUrl =
  import.meta.env.VITE_SUPABASE_URL
  || import.meta.env.NEXT_PUBLIC_SUPABASE_URL
  || "";
const supabasePublishableKey =
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY
  || import.meta.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
  || "";

export const supabaseConfigured =
  Boolean(supabaseUrl) && Boolean(supabasePublishableKey);

export const supabase: SupabaseClient | null = supabaseConfigured
  ? createBrowserClient(supabaseUrl, supabasePublishableKey)
  : null;

export async function checkSupabaseConnection(): Promise<{
  ok: boolean;
  status: number | null;
  error: string | null;
}> {
  if (!supabaseConfigured) {
    return {
      ok: false,
      status: null,
      error: "Supabase URL or publishable key is missing.",
    };
  }

  try {
    const response = await fetch(`${supabaseUrl}/auth/v1/health`, {
      method: "GET",
      headers: {
        apikey: supabasePublishableKey,
        Authorization: `Bearer ${supabasePublishableKey}`,
      },
    });
    return {
      ok: response.ok,
      status: response.status,
      error: response.ok ? null : await response.text(),
    };
  } catch (error) {
    return {
      ok: false,
      status: null,
      error: error instanceof Error ? error.message : String(error),
    };
  }
}
