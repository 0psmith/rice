// 쌀먹 Edge Function 공용 도우미.
// - 관리자(service role) 클라이언트 만들기: 키는 Supabase 가 함수 환경 변수로 넣어 줍니다. 저장소에는 두지 않습니다.
// - 요청의 사용자 토큰(Authorization: Bearer <access_token>)을 Auth 서버에 물어 확인합니다.
// - 응답은 언제나 JSON: 성공 {ok: true, ...}, 실패 {error: "<코드>"}.
import { createClient, type SupabaseClient, type User } from "npm:@supabase/supabase-js@2";

/** 관리자 키. 새 키(SUPABASE_SECRET_KEYS 의 "default")가 있으면 그것을, 없으면 예전 service role 키를 씁니다. */
function secretKey(): string {
  const keys = Deno.env.get("SUPABASE_SECRET_KEYS");
  if (keys) {
    try {
      const parsed = JSON.parse(keys) as Record<string, string>;
      if (parsed["default"]) return parsed["default"];
    } catch {
      // 모양이 이상하면 아래 예전 키로 넘어갑니다.
    }
  }
  const legacy = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (legacy) return legacy;
  throw new Error("관리자 키 환경 변수가 없습니다");
}

export function adminClient(): SupabaseClient {
  const url = Deno.env.get("SUPABASE_URL");
  if (!url) throw new Error("SUPABASE_URL 환경 변수가 없습니다");
  return createClient(url, secretKey(), {
    auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },
  });
}

const HEADERS = {
  "Content-Type": "application/json; charset=utf-8",
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-client-info",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

export function json(body: Record<string, unknown>, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: HEADERS });
}

export function fail(code: string, status: number): Response {
  return json({ error: code }, status);
}

/** OPTIONS 는 바로 답하고, POST 가 아니면 405. 그 밖에는 null (계속 처리). */
export function preflight(req: Request): Response | null {
  if (req.method === "OPTIONS") return new Response("ok", { headers: HEADERS });
  if (req.method !== "POST") return fail("method_not_allowed", 405);
  return null;
}

/** 토큰으로 사용자를 확인합니다. 토큰이 없거나 틀리거나 만료됐으면 null. */
export async function userFromToken(admin: SupabaseClient, token: string | null | undefined): Promise<User | null> {
  if (!token) return null;
  const { data, error } = await admin.auth.getUser(token);
  if (error || !data?.user) return null;
  return data.user;
}

/** Authorization: Bearer <토큰> 에서 토큰만 꺼냅니다. */
export function bearer(req: Request): string | null {
  const h = req.headers.get("Authorization") ?? "";
  const m = h.match(/^Bearer\s+(.+)$/i);
  return m ? m[1].trim() : null;
}

/**
 * auth 사용자를 지웁니다. 그 전에 DB 함수 admin_prepare_delete 가 pets 버킷 파일의 주인을 비우고
 * (공용 펫 그림이라 지우지 않음), 다른 버킷에 그 사람이 올린 파일 목록을 돌려주면 Storage API 로 지웁니다.
 * 파일 주인이 남아 있으면 사용자를 지울 수 없기 때문입니다. 실패하면 오류 코드 글자, 성공하면 null.
 */
export async function deleteUser(admin: SupabaseClient, userId: string): Promise<string | null> {
  const { data: objects, error: prepError } = await admin.rpc("admin_prepare_delete", { target: userId });
  if (prepError) {
    console.error("admin_prepare_delete", prepError);
    return "delete_failed";
  }
  const byBucket = new Map<string, string[]>();
  for (const o of (objects ?? []) as { bucket_id: string; name: string }[]) {
    const list = byBucket.get(o.bucket_id) ?? [];
    list.push(o.name);
    byBucket.set(o.bucket_id, list);
  }
  for (const [bucket, names] of byBucket) {
    for (let i = 0; i < names.length; i += 1000) {
      const { error } = await admin.storage.from(bucket).remove(names.slice(i, i + 1000));
      if (error) {
        console.error("storage remove", bucket, error);
        return "delete_failed";
      }
    }
  }
  const { error } = await admin.auth.admin.deleteUser(userId);
  if (error) {
    console.error("deleteUser", error);
    return "delete_failed";
  }
  return null;
}
