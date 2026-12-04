// account-merge: 둘로 나뉜 계정을 하나로 합칩니다.
// 요청: POST, 헤더 Authorization: Bearer <주 계정 access_token>,
//       본문 {"secondary_access_token": "<합칠 계정 access_token>", "keep_save": "primary" | "secondary"}
// 1. 두 토큰을 모두 확인합니다(두 계정에 차례로 로그인했다는 증명). 같은 사용자면 same_user.
// 2. DB 함수 admin_merge_accounts 가 한 트랜잭션으로 친구 관계·권한(높은 쪽)·고른 기록·만든 펫을 주 계정으로 옮기고,
//    합칠 계정의 프로필·기록·순위 요약을 지웁니다.
// 3. 합칠 계정의 auth 사용자를 지웁니다. 그 계정에 붙어 있던 로그인 방법(Google, 카카오)이 풀려나므로,
//    응답의 freed_providers 를 보고 앱이 주 계정에 직접 연결하게 안내합니다.
// 응답: {ok: true, freed_providers: [...], role: "...", kept_save: "primary" | "secondary"} 또는 {error: "<코드>"}.
// 2는 끝났는데 3이 실패하면 delete_failed 를 돌려줍니다. 같은 요청을 다시 보내면 이어서 끝냅니다.
import { adminClient, bearer, deleteUser, fail, json, preflight, userFromToken } from "../_shared/admin.ts";

Deno.serve(async (req) => {
  const early = preflight(req);
  if (early) return early;
  try {
    let body: Record<string, unknown>;
    try {
      body = await req.json();
    } catch {
      return fail("bad_request", 400);
    }
    const secondaryToken = body?.secondary_access_token;
    const keepSave = body?.keep_save;
    if (typeof secondaryToken !== "string" || !secondaryToken) return fail("bad_request", 400);
    if (keepSave !== "primary" && keepSave !== "secondary") return fail("keep_save_invalid", 400);

    const admin = adminClient();
    const primary = await userFromToken(admin, bearer(req));
    if (!primary) return fail("unauthorized", 401);
    const secondary = await userFromToken(admin, secondaryToken);
    if (!secondary) return fail("secondary_unauthorized", 401);
    if (secondary.id === primary.id) return fail("same_user", 400);

    const freed = [...new Set((secondary.identities ?? []).map((i) => i.provider))];

    const { data, error } = await admin.rpc("admin_merge_accounts", {
      p_primary: primary.id,
      p_secondary: secondary.id,
      keep_save: keepSave,
    });
    if (error) {
      console.error("admin_merge_accounts", error);
      const known = ["same_user", "keep_save_invalid", "not_found"];
      return known.includes(error.message) ? fail(error.message, 400) : fail("merge_failed", 500);
    }

    const err = await deleteUser(admin, secondary.id);
    if (err) return fail(err, 500);

    const result = (data ?? {}) as { role?: string; kept_save?: string };
    return json({ ok: true, freed_providers: freed, role: result.role ?? null, kept_save: result.kept_save ?? keepSave });
  } catch (e) {
    console.error(e);
    return fail("server_error", 500);
  }
});
