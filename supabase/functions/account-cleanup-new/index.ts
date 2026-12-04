// account-cleanup-new: "다른 방법으로 이미 가입했어요"를 고른 경우, 방금 만들어진 빈 사용자를 지웁니다.
// 프로필이 없고 만들어진 지 15분이 안 된 사용자만 지웁니다. 아니면 {error: "not_new"}.
// 요청: POST, 헤더 Authorization: Bearer <access_token>. 응답: {ok: true} 또는 {error: "<코드>"}.
import { adminClient, bearer, deleteUser, fail, json, preflight, userFromToken } from "../_shared/admin.ts";

const NEW_USER_MS = 15 * 60 * 1000;

Deno.serve(async (req) => {
  const early = preflight(req);
  if (early) return early;
  try {
    const admin = adminClient();
    const user = await userFromToken(admin, bearer(req));
    if (!user) return fail("unauthorized", 401);

    const created = Date.parse(user.created_at ?? "");
    if (!Number.isFinite(created) || Date.now() - created > NEW_USER_MS) return fail("not_new", 409);

    const { data: profile, error } = await admin
      .from("profiles").select("user_id").eq("user_id", user.id).maybeSingle();
    if (error) {
      console.error("profiles", error);
      return fail("server_error", 500);
    }
    if (profile) return fail("not_new", 409);

    const err = await deleteUser(admin, user.id);
    if (err) return fail(err, 500);
    return json({ ok: true });
  } catch (e) {
    console.error(e);
    return fail("server_error", 500);
  }
});
