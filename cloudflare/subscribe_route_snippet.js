// Cloudflare Worker (dc-jarvis-chat.kkandelo.workers.dev) 1회 추가 스니펫
// 기존 /holdings, /watchlist 처리 분기 바로 아래에 붙여넣으면
// 모바일에서 "알림 구독하기" 버튼 1번으로 data/push_subscription.json이 자동 저장됩니다.
//
// 전제: Worker 환경변수에 기존과 동일한 GITHUB_TOKEN (repo contents:write)이 설정되어 있어야 합니다.

if (url.pathname === "/subscribe" && request.method === "POST") {
  try {
    const body = await request.json();
    const sub = body && body.subscription ? body.subscription : body;
    if (!sub || !sub.endpoint || !sub.keys || !sub.keys.p256dh || !sub.keys.auth) {
      return new Response(JSON.stringify({ ok: false, error: "invalid_subscription" }), {
        status: 400,
        headers: { ...corsHeaders, "Content-Type": "application/json" },
      });
    }
    const repo = "kkandelo-arch/jarvis";
    const filePath = "data/push_subscription.json";
    const apiUrl = `https://api.github.com/repos/${repo}/contents/${filePath}`;
    const ghHeaders = {
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "dc-jarvis-worker",
      "Content-Type": "application/json",
    };

    let sha = undefined;
    const getRes = await fetch(apiUrl, { headers: ghHeaders });
    if (getRes.ok) {
      const existing = await getRes.json();
      sha = existing.sha;
    }

    const contentStr = JSON.stringify(sub, null, 2) + "\n";
    const b64 = btoa(unescape(encodeURIComponent(contentStr)));
    const putRes = await fetch(apiUrl, {
      method: "PUT",
      headers: ghHeaders,
      body: JSON.stringify({
        message: "chore: update web push subscription from mobile dashboard",
        content: b64,
        ...(sha ? { sha } : {}),
      }),
    });
    if (!putRes.ok) {
      const errTxt = await putRes.text();
      return new Response(JSON.stringify({ ok: false, error: "github_put_failed", detail: errTxt.slice(0, 200) }), {
        status: 502,
        headers: { ...corsHeaders, "Content-Type": "application/json" },
      });
    }

    return new Response(JSON.stringify({ ok: true, saved: true }), {
      status: 200,
      headers: { ...corsHeaders, "Content-Type": "application/json" },
    });
  } catch (err) {
    return new Response(JSON.stringify({ ok: false, error: String(err) }), {
      status: 500,
      headers: { ...corsHeaders, "Content-Type": "application/json" },
    });
  }
}
