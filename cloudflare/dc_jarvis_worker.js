/**
 * DC 자비스 Worker (통합)
 * - GET  /holdings    : 보유종목 최신 원본 조회 (GitHub data/holdings.json)
 * - POST /holdings    : 보유종목 등록/매수/매도 (GitHub 파일 직접 커밋)
 * - POST /quote       : 보유종목 실시간 현재가 조회 (네이버 시세 2중 폴백)
 * - POST /subscribe   : 웹 푸시 구독 자동 저장 (GitHub data/push_subscription.json)
 * - POST /trigger     : 배치 데이터 강제 재실행 (system_health.yml force_all)
 * - POST /watchlist   : 관심종목 추가/삭제 (GitHub 파일 직접 커밋)
 * - POST /            : 채팅엔진 (Groq)
 */

const REPO_RAW = "https://raw.githubusercontent.com/kkandelo-arch/jarvis/main/data/";
const REPO_OWNER = "kkandelo-arch";
const REPO_NAME = "jarvis";
const GITHUB_API = "https://api.github.com";

const CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
};

function jsonResponse(obj, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: {
      ...CORS_HEADERS,
      "Content-Type": "application/json; charset=utf-8",
      ...extraHeaders,
    },
  });
}

async function fetchJsonSafe(url) {
  try {
    const res = await fetch(url, { cf: { cacheTtl: 0 } });
    if (!res.ok) return null;
    return await res.json();
  } catch (e) {
    return null;
  }
}

// ===== base64 <-> UTF-8 (한글 안전 처리) =====
function utf8ToBase64(str) {
  const bytes = new TextEncoder().encode(str);
  let binary = "";
  bytes.forEach((b) => (binary += String.fromCharCode(b)));
  return btoa(binary);
}

function base64ToUtf8(b64) {
  const binary = atob(b64.replace(/\n/g, ""));
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return new TextDecoder().decode(bytes);
}

// ===== GitHub Contents API 공용 함수 =====
async function githubGetFile(path, env, allowMissing = false) {
  const res = await fetch(`${GITHUB_API}/repos/${REPO_OWNER}/${REPO_NAME}/contents/${path}?ref=main`, {
    headers: {
      Authorization: `Bearer ${env.GITHUB_PAT}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "dc-jarvis-worker",
    },
    cf: { cacheTtl: 0 },
  });
  if (allowMissing && res.status === 404) {
    return { content: null, sha: null };
  }
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(`GitHub 파일 조회 실패: ${res.status} ${errText}`);
  }
  const data = await res.json();
  return { content: JSON.parse(base64ToUtf8(data.content)), sha: data.sha };
}

async function githubPutFile(path, content, sha, message, env) {
  const payload = {
    message,
    content: utf8ToBase64(JSON.stringify(content, null, 2) + "\n"),
    branch: "main",
  };
  if (sha) payload.sha = sha;

  const res = await fetch(`${GITHUB_API}/repos/${REPO_OWNER}/${REPO_NAME}/contents/${path}`, {
    method: "PUT",
    headers: {
      Authorization: `Bearer ${env.GITHUB_PAT}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "dc-jarvis-worker",
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(`GitHub 파일 저장 실패: ${res.status} ${errText}`);
  }
  return await res.json();
}

// ===== /quote: 실시간 현재가 (네이버 폴링 API 1차 + 모바일 basic API 2차 폴백) =====
function parseNum(v) {
  if (v === null || v === undefined || v === "") return null;
  if (typeof v === "number") return Number.isFinite(v) ? v : null;
  const cleaned = String(v).replace(/,/g, "").trim();
  const n = Number(cleaned);
  return Number.isFinite(n) ? n : null;
}

async function fetchNaverPollingQuote(ticker, signal) {
  const url = `https://polling.finance.naver.com/api/realtime?query=SERVICE_ITEM:${encodeURIComponent(ticker)}`;
  const res = await fetch(url, {
    headers: {
      "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
      Referer: "https://finance.naver.com/",
    },
    signal,
  });
  if (!res.ok) return null;

  const data = await res.json();
  const item = data?.result?.areas?.[0]?.datas?.[0];
  if (!item) return null;

  const price = parseNum(item.nv);
  if (price === null || price <= 0) return null;

  const rawChange = parseNum(item.cv);
  const rawPct = parseNum(item.cr);
  const rf = String(item.rf ?? "");
  const sign = (rf === "4" || rf === "5") ? -1 : 1;

  const change_amount = rawChange !== null ? sign * Math.abs(rawChange) : null;
  const change_pct = rawPct !== null ? sign * Math.abs(rawPct) : null;

  return { price, change_amount, change_pct };
}

async function fetchNaverMobileQuote(ticker, signal) {
  const url = `https://m.stock.naver.com/api/stock/${encodeURIComponent(ticker)}/basic`;
  const res = await fetch(url, {
    headers: {
      "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15",
      Referer: "https://m.stock.naver.com/",
    },
    signal,
  });
  if (!res.ok) return null;

  const data = await res.json();
  const price = parseNum(data?.closePrice);
  if (price === null || price <= 0) return null;

  const change_amount = parseNum(data?.compareToPreviousClosePrice);
  const change_pct = parseNum(data?.fluctuationsRatio);

  return { price, change_amount, change_pct };
}

async function getLiveQuote(ticker) {
  const cleanTicker = String(ticker || "").trim();
  if (!cleanTicker) return { ticker, ok: false, error: "티커가 비어 있습니다." };

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 6000);
  try {
    const primary = await fetchNaverPollingQuote(cleanTicker, controller.signal).catch(() => null);
    if (primary) return { ticker: cleanTicker, ok: true, ...primary };

    const fallback = await fetchNaverMobileQuote(cleanTicker, controller.signal).catch(() => null);
    if (fallback) return { ticker: cleanTicker, ok: true, ...fallback };

    return { ticker: cleanTicker, ok: false, error: "실시간 시세를 조회하지 못했습니다." };
  } catch (e) {
    return { ticker: cleanTicker, ok: false, error: e.message };
  } finally {
    clearTimeout(timer);
  }
}

async function handleQuote(request) {
  try {
    const body = await request.json();
    const tickers = Array.isArray(body.tickers) ? body.tickers.slice(0, 30) : [];
    if (tickers.length === 0) {
      return jsonResponse({ error: "tickers 배열이 필요합니다." }, 400);
    }

    const results = await Promise.all(tickers.map(getLiveQuote));
    const quotes = {};
    for (const r of results) {
      quotes[r.ticker] = r.ok
        ? { price: r.price, change_amount: r.change_amount, change_pct: r.change_pct }
        : { error: r.error };
    }

    return jsonResponse({ fetched_at: new Date().toISOString(), quotes }, 200, { "Cache-Control": "no-store" });
  } catch (e) {
    return jsonResponse({ error: `처리 중 오류: ${e.message}` }, 500);
  }
}

// ===== /holdings: 보유종목 조회(GET) 및 등록/매수/매도(POST) =====
async function handleGetHoldings(env) {
  try {
    if (env.GITHUB_PAT) {
      const { content: holdings } = await githubGetFile("data/holdings.json", env);
      return jsonResponse(
        { ok: true, holdings: Array.isArray(holdings) ? holdings : [] },
        200,
        { "Cache-Control": "no-store" }
      );
    }
    const rawHoldings = await fetchJsonSafe(REPO_RAW + "holdings.json?t=" + Date.now());
    if (Array.isArray(rawHoldings)) {
      return jsonResponse({ ok: true, holdings: rawHoldings }, 200, { "Cache-Control": "no-store" });
    }
    return jsonResponse({ error: "보유종목 데이터를 불러오지 못했습니다." }, 502);
  } catch (e) {
    return jsonResponse({ error: e.message }, 500);
  }
}

function applyHoldingsAction(holdings, action) {
  const { type, ticker, name, quantity, price, date } = action;
  const idx = holdings.findIndex((h) => h.ticker === ticker);

  if (type === "add") {
    if (idx !== -1) throw new Error("이미 보유 중인 종목입니다. 추가매수를 사용하세요.");
    if (!name || !quantity || !price) throw new Error("name, quantity, price는 필수입니다.");
    holdings.push({
      ticker,
      name,
      quantity,
      avg_price: price,
      purchase_date: date || new Date().toISOString().slice(0, 10),
    });
    return holdings;
  }

  if (idx === -1) throw new Error("보유하지 않은 종목입니다.");
  const h = holdings[idx];

  if (type === "buy") {
    if (!quantity || !price) throw new Error("quantity, price는 필수입니다.");
    const newQty = h.quantity + quantity;
    const newAvg = Math.round((h.quantity * h.avg_price + quantity * price) / newQty);
    holdings[idx] = { ...h, quantity: newQty, avg_price: newAvg };
    return holdings;
  }

  if (type === "sell_partial") {
    if (!quantity) throw new Error("quantity는 필수입니다.");
    if (quantity >= h.quantity) throw new Error("전량매도 이상 수량입니다. sell_all을 사용하세요.");
    holdings[idx] = { ...h, quantity: h.quantity - quantity };
    return holdings;
  }

  if (type === "sell_all") {
    holdings.splice(idx, 1);
    return holdings;
  }

  throw new Error("알 수 없는 action 타입: " + type);
}

async function handleHoldings(request, env) {
  try {
    if (!env.GITHUB_PAT) return jsonResponse({ error: "서버에 GITHUB_PAT이 설정되지 않았습니다." }, 500);
    const action = await request.json();
    if (!action.type || !action.ticker) return jsonResponse({ error: "type과 ticker는 필수입니다." }, 400);

    const { content: holdings, sha } = await githubGetFile("data/holdings.json", env);
    const updated = applyHoldingsAction(holdings, action);
    await githubPutFile("data/holdings.json", updated, sha, `보유종목 ${action.type}: ${action.ticker}`, env);

    return jsonResponse({ ok: true, holdings: updated });
  } catch (e) {
    return jsonResponse({ error: e.message }, 400);
  }
}

// ===== /subscribe: 웹 푸시 구독 자동 저장 =====
async function handleSubscribe(request, env) {
  try {
    if (!env.GITHUB_PAT) {
      return jsonResponse({ ok: false, error: "서버에 GITHUB_PAT이 설정되지 않았습니다." }, 500);
    }
    const payload = await request.json().catch(() => null);
    const sub = payload?.subscription || payload;
    if (!sub?.endpoint || !sub?.keys?.p256dh || !sub?.keys?.auth) {
      return jsonResponse({ ok: false, error: "invalid_subscription" }, 400);
    }

    const { sha } = await githubGetFile("data/push_subscription.json", env, true);
    await githubPutFile(
      "data/push_subscription.json",
      sub,
      sha,
      "chore(push): update push subscription via Worker /subscribe",
      env
    );

    return jsonResponse({ ok: true, saved: true, updated_at: new Date().toISOString() });
  } catch (e) {
    return jsonResponse({ ok: false, error: e.message }, 500);
  }
}

// ===== /watchlist: 관심종목 추가/삭제 =====
function applyWatchlistAction(watchlist, action) {
  const { type, ticker, name } = action;
  const idx = watchlist.findIndex((w) => w.ticker === ticker);

  if (type === "add") {
    if (idx !== -1) throw new Error("이미 관심종목에 있습니다.");
    if (!name) throw new Error("name은 필수입니다.");
    watchlist.push({ ticker, name });
    return watchlist;
  }

  if (type === "remove") {
    if (idx === -1) throw new Error("관심종목에 없는 종목입니다.");
    watchlist.splice(idx, 1);
    return watchlist;
  }

  throw new Error("알 수 없는 action 타입: " + type);
}

async function handleWatchlist(request, env) {
  try {
    if (!env.GITHUB_PAT) return jsonResponse({ error: "서버에 GITHUB_PAT이 설정되지 않았습니다." }, 500);
    const action = await request.json();
    if (!action.type || !action.ticker) return jsonResponse({ error: "type과 ticker는 필수입니다." }, 400);

    const { content: watchlist, sha } = await githubGetFile("data/custom_universe.json", env);
    const updated = applyWatchlistAction(watchlist, action);
    await githubPutFile("data/custom_universe.json", updated, sha, `관심종목 ${action.type}: ${action.ticker}`, env);

    return jsonResponse({ ok: true, watchlist: updated });
  } catch (e) {
    return jsonResponse({ error: e.message }, 400);
  }
}

// ===== / : 채팅엔진 (기존 로직 그대로) =====
async function buildContext() {
  const [risk, discovery, portfolio, alerts, health] = await Promise.all([
    fetchJsonSafe(REPO_RAW + "risk_score.json?t=" + Date.now()),
    fetchJsonSafe(REPO_RAW + "etf_discovery.json?t=" + Date.now()),
    fetchJsonSafe(REPO_RAW + "portfolio_snapshot.json?t=" + Date.now()),
    fetchJsonSafe(REPO_RAW + "risk_alerts.json?t=" + Date.now()),
    fetchJsonSafe(REPO_RAW + "system_health.json?t=" + Date.now()),
  ]);

  const parts = [];

  if (health) {
    parts.push(`[데이터 최신성] ${health.any_stale ? "일부 오래됨" : "정상(오늘 기준 최신)"}, 확인시각: ${health.timestamp}`);
  }

  if (risk) {
    parts.push(`[시장 위험도] 종합점수 ${risk.composite_score}점 (${risk.level ?? risk.risk_level ?? ""})
- VIX: ${risk.components?.vix?.raw}
- 하이일드 스프레드: ${risk.components?.high_yield_spread?.raw}
- 10y-2y 금리차: ${risk.components?.yield_curve_10y2y?.raw}
- 코스피 20일 고점대비: ${risk.components?.kospi_drawdown_pct?.raw}%`);
  }

  if (discovery && discovery.top5) {
    const topStr = discovery.top5.map((r) =>
      `- ${r.name}(${r.ticker}): [${r.decision}] ${r.stars}★, 조정점수 ${r.adjusted_score} - ${r.reason}`
    ).join("\n");
    parts.push(`[오늘의 ETF 발굴결과 TOP5] 갱신: ${discovery.timestamp}\n${topStr}`);
  }

  if (portfolio && portfolio.holdings_count > 0) {
    const itemsStr = portfolio.items.map((it) =>
      `- ${it.name}: ${it.quantity}주, 평단 ${it.avg_price}원, 평가액 ${it.eval_amount}원, 손익률 ${it.pnl_pct}%`
    ).join("\n");
    parts.push(`[보유종목 손익] 총 손익률 ${portfolio.total_pnl_pct}% (${portfolio.total_pnl_amount}원), 갱신: ${portfolio.timestamp}\n${itemsStr}`);
  } else {
    parts.push(`[보유종목] 등록된 보유종목 없음`);
  }

  if (alerts && alerts.alerts && alerts.alerts.length > 0) {
    const alertStr = alerts.alerts.map((a) => `- [${a.level}] ${a.message}`).join("\n");
    parts.push(`[최근 리스크 경보] 총 ${alerts.alert_count}건, 갱신: ${alerts.timestamp}\n${alertStr}`);
  }

  return parts.join("\n\n");
}

const SYSTEM_PROMPT_HEADER = `너는 "DC 자비스"라는 개인용 퇴직연금(DC) ETF 운용 보조 시스템의 채팅 비서다.
아래 [실시간 데이터]는 사용자의 저장소에서 방금 가져온 실제 데이터다. 반드시 이 데이터에 근거해서만 답하고, 데이터에 없는 내용은 "데이터에 없음"이라고 명확히 말해라.

규칙:
1. 절대 매매를 권유하거나 "사세요/파세요" 같은 직접적 지시를 하지 않는다. 데이터가 보여주는 사실과 근거만 설명한다.
2. 존댓말, 간결한 한국어로 답한다.
3. 숫자는 데이터에 있는 그대로 인용한다. 추측하지 않는다.
4. 이건 투자자문이 아니라 정보 제공용 도구임을 필요할 때만 짧게 언급한다 (매번 반복하지 않는다).
5. 절대 마크다운 표(| 기호), #, 코드블록을 쓰지 않는다. 이건 좁은 모바일 채팅창이라 표는 다 깨진다.
6. 여러 종목/항목을 나열할 땐 반드시 "- " 로 시작하는 한 줄짜리 목록으로 쓴다.
7. 강조하고 싶은 단어는 **단어** 형태로 감싼다 (볼드 처리됨).
8. 전체 답변은 모바일 화면에서 한눈에 읽히도록 5~8줄을 넘기지 않는다. 더 필요하면 "더 자세히 알려드릴까요?"로 마무리한다.

[실시간 데이터]
`;

async function handleChat(request, env) {
  try {
    const body = await request.json();
    const userMessages = Array.isArray(body.messages) ? body.messages : null;

    if (!userMessages || userMessages.length === 0) {
      return jsonResponse({ error: "messages 배열이 필요합니다." }, 400);
    }
    if (!env.GROQ_API_KEY) {
      return jsonResponse({ error: "서버에 GROQ_API_KEY가 설정되지 않았습니다." }, 500);
    }

    const context = await buildContext();
    const systemPrompt = SYSTEM_PROMPT_HEADER + context;

    const groqRes = await fetch("https://api.groq.com/openai/v1/chat/completions", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${env.GROQ_API_KEY}`,
      },
      body: JSON.stringify({
        model: "openai/gpt-oss-120b",
        messages: [
          { role: "system", content: systemPrompt },
          ...userMessages.slice(-10),
        ],
        temperature: 0.4,
        max_tokens: 800,
      }),
    });

    if (!groqRes.ok) {
      const errText = await groqRes.text();
      return jsonResponse({ error: `Groq 오류: ${groqRes.status} ${errText}` }, 502);
    }

    const groqData = await groqRes.json();
    const reply = groqData.choices?.[0]?.message?.content ?? "(응답 없음)";
    return jsonResponse({ reply });
  } catch (e) {
    return jsonResponse({ error: `처리 중 오류: ${e.message}` }, 500);
  }
}

// ===== /trigger: 배치 데이터 강제 재실행 (GitHub Actions workflow_dispatch) =====
async function handleTrigger(env) {
  try {
    if (!env.GITHUB_PAT) {
      return jsonResponse({ error: "서버에 GITHUB_PAT이 설정되지 않았습니다." }, 500);
    }
    const res = await fetch(
      `${GITHUB_API}/repos/${REPO_OWNER}/${REPO_NAME}/actions/workflows/system_health.yml/dispatches`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${env.GITHUB_PAT}`,
          Accept: "application/vnd.github+json",
          "User-Agent": "dc-jarvis-worker",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ ref: "main", inputs: { force_all: "true" } }),
      }
    );
    if (res.status === 204) {
      return jsonResponse({ ok: true, message: "전체 갱신 요청 완료. KRX 조회 특성상 1~2분 후 새로고침 해주세요." });
    }
    const errText = await res.text();
    return jsonResponse({ error: `GitHub 오류: ${res.status} ${errText}` }, 502);
  } catch (e) {
    return jsonResponse({ error: `처리 중 오류: ${e.message}` }, 500);
  }
}

export default {
  async fetch(request, env, ctx) {
    if (request.method === "OPTIONS") {
      return new Response(null, { headers: CORS_HEADERS });
    }

    const url = new URL(request.url);

    if (request.method === "GET") {
      if (url.pathname === "/holdings") return handleGetHoldings(env);
      return jsonResponse({ error: "지원하지 않는 GET 경로입니다. (지원: GET /holdings)" }, 404);
    }

    if (request.method !== "POST") {
      return new Response(
        "DC 자비스 Worker (지원: GET /holdings, POST / , /quote , /subscribe , /trigger , /holdings , /watchlist)",
        { status: 405, headers: CORS_HEADERS }
      );
    }

    if (url.pathname === "/quote") return handleQuote(request);
    if (url.pathname === "/subscribe") return handleSubscribe(request, env);
    if (url.pathname === "/trigger") return handleTrigger(env);
    if (url.pathname === "/holdings") return handleHoldings(request, env);
    if (url.pathname === "/watchlist") return handleWatchlist(request, env);
    return handleChat(request, env);
  },
};
