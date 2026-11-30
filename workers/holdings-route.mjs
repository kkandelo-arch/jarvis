const DEFAULT_OWNER = "kkandelo-arch";
const DEFAULT_REPO = "jarvis";
const DEFAULT_BRANCH = "main";
const HOLDINGS_PATH = "data/holdings.json";
const ALLOWED_ORIGIN = "https://kkandelo-arch.github.io";

function jsonResponse(body, status, origin = ALLOWED_ORIGIN) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "Access-Control-Allow-Origin": origin,
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type, Authorization",
      "Vary": "Origin",
    },
  });
}

function encodeBase64Utf8(value) {
  const bytes = new TextEncoder().encode(value);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(binary);
}

function decodeBase64Utf8(value) {
  const binary = atob(value.replace(/\s/g, ""));
  const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

function validateTicker(ticker) {
  return typeof ticker === "string" && /^[0-9A-Z]{6}$/.test(ticker);
}

function validateQuantity(quantity) {
  return Number.isSafeInteger(quantity) && quantity > 0;
}

function validatePrice(price) {
  return Number.isFinite(price) && price > 0;
}

export function applyHoldingsOperation(current, payload, today = new Date().toISOString().slice(0, 10)) {
  if (!Array.isArray(current)) throw new Error("보유종목 데이터 형식이 올바르지 않습니다.");
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
    throw new Error("요청 데이터 형식이 올바르지 않습니다.");
  }

  const { type, ticker } = payload;
  if (!validateTicker(ticker)) throw new Error("종목코드는 영문 대문자 또는 숫자 6자리여야 합니다.");

  const holdings = current.map((item) => ({ ...item }));
  const index = holdings.findIndex((item) => item.ticker === ticker);

  if (type === "add") {
    const { name, quantity, price } = payload;
    if (index !== -1) throw new Error("이미 등록된 종목입니다. 추가매수를 이용해주세요.");
    if (typeof name !== "string" || !name.trim() || name.length > 100) throw new Error("종목명이 올바르지 않습니다.");
    if (!validateQuantity(quantity)) throw new Error("수량은 1 이상의 정수여야 합니다.");
    if (!validatePrice(price)) throw new Error("매수 단가는 0보다 큰 숫자여야 합니다.");
    holdings.push({
      ticker,
      name: name.trim(),
      quantity,
      avg_price: Math.round(price),
      purchase_date: today,
    });
    return holdings;
  }

  if (index === -1) throw new Error("보유종목에서 해당 종목을 찾을 수 없습니다.");
  const item = holdings[index];
  const oldQuantity = Number(item.quantity);
  const oldPrice = Number(item.avg_price);
  if (!Number.isSafeInteger(oldQuantity) || oldQuantity <= 0 || !validatePrice(oldPrice)) {
    throw new Error("기존 보유종목 데이터가 올바르지 않아 변경을 중단했습니다.");
  }

  if (type === "buy") {
    const { quantity, price } = payload;
    if (!validateQuantity(quantity)) throw new Error("추가매수 수량은 1 이상의 정수여야 합니다.");
    if (!validatePrice(price)) throw new Error("추가매수 단가는 0보다 큰 숫자여야 합니다.");
    const nextQuantity = oldQuantity + quantity;
    if (!Number.isSafeInteger(nextQuantity)) throw new Error("보유 수량이 허용 범위를 초과합니다.");
    item.avg_price = Math.round(((oldQuantity * oldPrice) + (quantity * price)) / nextQuantity);
    item.quantity = nextQuantity;
    return holdings;
  }

  if (type === "sell_partial" || type === "sell_all") {
    const quantity = type === "sell_all" ? oldQuantity : payload.quantity;
    if (!validateQuantity(quantity)) throw new Error("매도 수량은 1 이상의 정수여야 합니다.");
    if (quantity > oldQuantity) throw new Error("매도 수량이 보유 수량보다 많습니다.");
    if (quantity === oldQuantity) holdings.splice(index, 1);
    else item.quantity = oldQuantity - quantity;
    return holdings;
  }

  throw new Error("지원하지 않는 종목 처리 유형입니다.");
}

async function githubRequest(url, token, init = {}) {
  const response = await fetch(url, {
    ...init,
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: "Bearer " + token,
      "X-GitHub-Api-Version": "2022-11-28",
      ...(init.headers || {}),
    },
  });
  return response;
}

async function readHoldings(env) {
  const owner = env.GITHUB_OWNER || DEFAULT_OWNER;
  const repo = env.GITHUB_REPO || DEFAULT_REPO;
  const branch = env.GITHUB_BRANCH || DEFAULT_BRANCH;
  const url = `https://api.github.com/repos/${owner}/${repo}/contents/${HOLDINGS_PATH}?ref=${encodeURIComponent(branch)}`;
  const response = await githubRequest(url, env.GITHUB_TOKEN);
  if (!response.ok) throw new Error(`GitHub에서 보유종목을 읽지 못했습니다 (HTTP ${response.status}).`);
  const file = await response.json();
  if (!file.content || file.encoding !== "base64") throw new Error("GitHub 보유종목 파일 형식이 올바르지 않습니다.");
  let holdings;
  try { holdings = JSON.parse(decodeBase64Utf8(file.content)); }
  catch { throw new Error("보유종목 JSON을 해석할 수 없습니다."); }
  if (!Array.isArray(holdings)) throw new Error("보유종목 JSON은 배열이어야 합니다.");
  return { holdings, sha: file.sha, owner, repo, branch };
}

async function writeHoldings(env, state, holdings, message) {
  const url = `https://api.github.com/repos/${state.owner}/${state.repo}/contents/${HOLDINGS_PATH}`;
  const response = await githubRequest(url, env.GITHUB_TOKEN, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message,
      content: encodeBase64Utf8(JSON.stringify(holdings, null, 2) + "\n"),
      sha: state.sha,
      branch: state.branch,
    }),
  });
  if (!response.ok) {
    const detail = await response.text();
    const error = new Error(`GitHub 저장 실패 (HTTP ${response.status}).`);
    error.status = response.status;
    error.detail = detail.slice(0, 500);
    throw error;
  }
  return response.json();
}

export async function handleHoldingsRoute(request, env) {
  const url = new URL(request.url);
  if (url.pathname !== "/holdings") return null;

  const origin = request.headers.get("Origin") || "";
  if (origin && origin !== ALLOWED_ORIGIN) return jsonResponse({ error: "허용되지 않은 요청 출처입니다." }, 403);
  if (request.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: {
      "Access-Control-Allow-Origin": ALLOWED_ORIGIN,
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type, Authorization",
      "Vary": "Origin",
    }});
  }
  if (!["GET", "POST"].includes(request.method)) {
    return jsonResponse({ error: "지원하지 않는 요청 방식입니다." }, 405);
  }
  if (!env.GITHUB_TOKEN) return jsonResponse({ error: "서버 GitHub 저장 권한 설정이 필요합니다." }, 503);

  try {
    if (request.method === "GET") {
      const state = await readHoldings(env);
      return jsonResponse({ holdings: state.holdings }, 200);
    }

    if (!env.HOLDINGS_ACCESS_KEY) {
      return jsonResponse({ error: "보유종목 등록 보호키 설정이 필요합니다." }, 503);
    }
    const suppliedKey = request.headers.get("Authorization") || "";
    if (suppliedKey !== "Bearer " + env.HOLDINGS_ACCESS_KEY) {
      return jsonResponse({ error: "보유종목 등록 보호키가 올바르지 않습니다." }, 401);
    }

    let payload;
    try { payload = await request.json(); }
    catch { return jsonResponse({ error: "요청 본문이 올바른 JSON이 아닙니다." }, 400); }

    // SHA 충돌 시 최신 파일을 다시 읽고 한 번 더 반영합니다.
    for (let attempt = 0; attempt < 3; attempt++) {
      const state = await readHoldings(env);
      let next;
      try { next = applyHoldingsOperation(state.holdings, payload); }
      catch (error) { return jsonResponse({ error: error.message }, 400); }

      try {
        await writeHoldings(env, state, next, `보유종목 ${payload.type}: ${payload.ticker}`);
        return jsonResponse({ ok: true, ticker: payload.ticker, holdings: next }, 200);
      } catch (error) {
        if ((error.status === 409 || error.status === 422) && attempt < 2) continue;
        console.error("holdings write failed", error.status || "unknown", error.detail || error.message);
        return jsonResponse({ error: error.status ? error.message : "보유종목 저장 중 오류가 발생했습니다." }, 502);
      }
    }
    return jsonResponse({ error: "동시 저장이 반복되어 반영하지 못했습니다. 잠시 후 다시 시도해주세요." }, 409);
  } catch (error) {
    console.error("holdings route failed", error.message);
    return jsonResponse({ error: error.message || "보유종목 처리 중 오류가 발생했습니다." }, 502);
  }
}
