import test from "node:test";
import assert from "node:assert/strict";
import { handleHoldingsRoute } from "../workers/holdings-route.mjs";

const ORIGIN = "https://kkandelo-arch.github.io";
const env = { GITHUB_TOKEN: "test-token", GITHUB_OWNER: "kkandelo-arch", GITHUB_REPO: "jarvis", GITHUB_BRANCH: "main" };
const initial = [{ ticker: "0183J0", name: "TIGER 미국우주테크", quantity: 10, avg_price: 12028 }];

function githubFile(holdings, sha = "initial-sha") {
  return {
    sha,
    encoding: "base64",
    content: Buffer.from(JSON.stringify(holdings), "utf8").toString("base64"),
  };
}

function request(method, body) {
  return new Request("https://worker.example/holdings", {
    method,
    headers: { Origin: ORIGIN, ...(body ? { "Content-Type": "application/json" } : {}) },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
}

test("GET /holdings returns the current GitHub holdings file", async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = originalFetch; });
  let requestedUrl = "";
  globalThis.fetch = async (url, init = {}) => {
    requestedUrl = String(url);
    assert.equal(init.headers.Authorization, "Bearer test-token");
    return new Response(JSON.stringify(githubFile(initial)), { status: 200 });
  };

  const response = await handleHoldingsRoute(request("GET"), env);
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("Access-Control-Allow-Origin"), ORIGIN);
  assert.deepEqual((await response.json()).holdings, initial);
  assert.match(requestedUrl, /contents\/data\/holdings\.json\?ref=main$/);
});

test("POST /holdings writes the validated new holding to GitHub before returning success", async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = originalFetch; });
  let putBody;
  let putUrl = "";
  globalThis.fetch = async (url, init = {}) => {
    if (!init.method) return new Response(JSON.stringify(githubFile(initial)), { status: 200 });
    putUrl = String(url);
    assert.equal(init.method, "PUT");
    putBody = JSON.parse(init.body);
    assert.equal(putBody.sha, "initial-sha");
    return new Response(JSON.stringify({ commit: { sha: "saved-commit" } }), { status: 201 });
  };

  const response = await handleHoldingsRoute(request("POST", {
    type: "add", ticker: "069500", name: "KODEX 200", quantity: 3, price: 35000,
  }), env);
  const data = await response.json();
  assert.equal(response.status, 200);
  assert.equal(data.ok, true);
  assert.equal(data.holdings.length, 2);
  assert.equal(data.holdings[1].ticker, "069500");
  assert.match(putUrl, /contents\/data\/holdings\.json$/);
  const written = JSON.parse(Buffer.from(putBody.content, "base64").toString("utf8"));
  assert.equal(written[1].ticker, "069500");
  assert.equal(written[1].quantity, 3);
});

test("POST /holdings rejects duplicate ticker without writing", async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = originalFetch; });
  let writes = 0;
  globalThis.fetch = async (_url, init = {}) => {
    if (init.method === "PUT") writes++;
    return new Response(JSON.stringify(githubFile(initial)), { status: 200 });
  };

  const response = await handleHoldingsRoute(request("POST", {
    type: "add", ticker: "0183J0", name: "중복", quantity: 1, price: 10000,
  }), env);
  assert.equal(response.status, 400);
  assert.match((await response.json()).error, /이미 등록된 종목/);
  assert.equal(writes, 0);
});

test("requests from an unapproved origin are rejected before GitHub access", async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => { globalThis.fetch = originalFetch; });
  let githubCalls = 0;
  globalThis.fetch = async () => { githubCalls++; throw new Error("unexpected GitHub request"); };

  const response = await handleHoldingsRoute(new Request("https://worker.example/holdings", {
    method: "GET", headers: { Origin: "https://attacker.example" },
  }), env);
  assert.equal(response.status, 403);
  assert.equal(githubCalls, 0);
});

test("missing GitHub token returns a configuration error", async () => {
  const response = await handleHoldingsRoute(request("GET"), {});
  assert.equal(response.status, 503);
  assert.match((await response.json()).error, /권한 설정/);
});
