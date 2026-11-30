import test from "node:test";
import assert from "node:assert/strict";
import { applyHoldingsOperation } from "../workers/holdings-route.mjs";

const seed = [{ ticker: "0183J0", name: "TIGER 미국우주테크", quantity: 10, avg_price: 12028 }];

test("신규 보유종목 등록", () => {
  const result = applyHoldingsOperation(seed, {
    type: "add", ticker: "069500", name: "KODEX 200", quantity: 3, price: 35000,
  }, "2026-11-30");
  assert.equal(result.length, 2);
  assert.equal(result[1].ticker, "069500");
  assert.equal(result[1].quantity, 3);
});

test("중복 신규 등록 차단", () => {
  assert.throws(() => applyHoldingsOperation(seed, {
    type: "add", ticker: "0183J0", name: "중복", quantity: 1, price: 10000,
  }), /이미 등록된 종목/);
});

test("추가매수 시 가중평균단가 계산", () => {
  const result = applyHoldingsOperation(seed, {
    type: "buy", ticker: "0183J0", quantity: 10, price: 14028,
  });
  assert.equal(result[0].quantity, 20);
  assert.equal(result[0].avg_price, 13028);
});

test("부분매도 후 수량 유지", () => {
  const result = applyHoldingsOperation(seed, {
    type: "sell_partial", ticker: "0183J0", quantity: 4,
  });
  assert.equal(result[0].quantity, 6);
});

test("전량매도 시 종목 제거", () => {
  assert.deepEqual(applyHoldingsOperation(seed, {
    type: "sell_all", ticker: "0183J0",
  }), []);
});

test("보유수량을 초과하는 매도 차단", () => {
  assert.throws(() => applyHoldingsOperation(seed, {
    type: "sell_partial", ticker: "0183J0", quantity: 11,
  }), /보유 수량보다 많습니다/);
});

test("잘못된 종목코드·수량 차단", () => {
  assert.throws(() => applyHoldingsOperation(seed, {
    type: "add", ticker: "123", name: "오류", quantity: 1, price: 100,
  }), /종목코드/);
  assert.throws(() => applyHoldingsOperation(seed, {
    type: "add", ticker: "123456", name: "오류", quantity: 0, price: 100,
  }), /수량/);
});
