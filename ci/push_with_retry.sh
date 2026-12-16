#!/usr/bin/env bash
# 결과 커밋을 같은 브랜치에 push한다. 다른 워크플로가 먼저 push해 거부되면
# pull(-X ours) 뒤 지수 백오프로 다시 시도한다 (D1-1, B19).
set -u
BR="${GITHUB_REF_NAME:-main}"
for i in 1 2 3 4 5; do
  if git pull --no-rebase --no-edit -X ours origin "$BR" && git push origin "HEAD:$BR"; then
    exit 0
  fi
  git merge --abort 2>/dev/null || true
  wait_s=$(( (1 << i) + RANDOM % 5 ))
  echo "[경고] push 실패 ${i}/5, ${wait_s}초 뒤 다시 시도"
  sleep "$wait_s"
done
echo "[오류] push 5회 실패"
exit 1
