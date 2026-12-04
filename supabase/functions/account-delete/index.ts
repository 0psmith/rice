// account-delete: 로그인한 본인의 계정을 지웁니다.
// auth 사용자를 지우면 프로필·기록·순위 요약·친구 관계가 함께 지워집니다(외래 키 on delete cascade).
// 본인이 만든 서버 펫과 pets 버킷 그림은 모두가 쓰는 것이라 지우지 않습니다(pets.created_by 만 비워짐).
// 요청: POST, 헤더 Authorization: Bearer <access_token>. 응답: {ok: true} 또는 {error: "<코드>"}.
import { adminClient, bearer, deleteUser, fail, json, preflight, userFromToken } from "../_shared/admin.ts";

Deno.serve(async (req) => {
  const early = preflight(req);
  if (early) return early;
  try {
    const admin = adminClient();
    const user = await userFromToken(admin, bearer(req));
    if (!user) return fail("unauthorized", 401);
    const err = await deleteUser(admin, user.id);
    if (err) return fail(err, 500);
    return json({ ok: true });
  } catch (e) {
    console.error(e);
    return fail("server_error", 500);
  }
});
